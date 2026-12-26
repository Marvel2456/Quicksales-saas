from django.db import models
from account.models import Organization
import uuid
from django.core.validators import MinValueValidator
from django.db.models import Q, UniqueConstraint, CheckConstraint
from django.utils import timezone
from decimal import Decimal


class Plan(models.Model):
    TIER_CHOICES = (
        ('free', 'Free'),
        ('basic', 'Basic'),
        ('growth', 'Growth'),
        ('premium', 'Premium'),
        ('invoice', 'Invoice'),
        ('online_vendor', 'Online Vendor (Invoice & Inventory)'),
        ('online_vendor_store', 'Online Vendor (Online Store)'),
    )
    PLAN_CATEGORY_CHOICES = (
        ('standard', 'Standard Business'),
        ('online_vendor', 'Online Vendors'),
    )
    SIZE_CHOICES = (
        ('starter', 'Starter'),
        ('large', 'Large'),
        ('xl', 'XL'),
    )
    BILLING_FREQUENCY_CHOICES = (
        ('monthly', 'Monthly'),
        ('quarterly', 'Quarterly'),
        ('annually', 'Annually'),
    )
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=255, blank=True, null=True)
    plan_category = models.CharField(max_length=30, choices=PLAN_CATEGORY_CHOICES, default='standard', db_index=True)
    show_on_landing = models.BooleanField(default=True, help_text="Show this plan on the public landing page pricing section")
    tier = models.CharField(max_length=30, choices=TIER_CHOICES, default='basic')
    size = models.CharField(max_length=20, choices=SIZE_CHOICES, default='starter')
    billing_frequency = models.CharField(max_length=20, choices=BILLING_FREQUENCY_CHOICES, default='monthly')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    price_usd = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    duration_in_days = models.PositiveIntegerField(default=30)
    description = models.TextField(blank=True, null=True)
    max_users = models.IntegerField(default=1)
    max_branches = models.IntegerField(default=1, blank=True, null=True)
    max_products = models.IntegerField(default=100, blank=True, null=True)
    has_inventory = models.BooleanField(default=True, help_text="Enable Inventory management for this plan")
    has_invoices = models.BooleanField(default=True, help_text="Enable Invoices & PDF generation for this plan")
    disable_store = models.BooleanField(default=False, help_text="Disable in-person POS Store feature")
    has_online_store = models.BooleanField(default=True, help_text="Enable online storefront, customer catalog link, and web orders for this plan")
    created_at = models.DateTimeField(auto_now_add=True, blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, blank=True, null=True)

    @property
    def has_unlimited_products(self):
        return self.max_products is not None and self.max_products > 5000

    @property
    def has_unlimited_users(self):
        return self.max_users is not None and self.max_users > 5000

    def __str__(self):
        if self.name:
            return self.name
        return f"{self.get_tier_display()} - {self.get_size_display()} ({self.get_billing_frequency_display()})"
    
    class Meta:
        ordering = ['tier', 'size', 'billing_frequency']
        unique_together = ('tier', 'size', 'billing_frequency')
    

class Coupon(models.Model):
    TYPE_CHOICES = (
        ('percent', 'Percent Off'),
        ('fixed', 'Fixed Amount'),
        ('free_month', 'Free Month'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    code = models.CharField(max_length=50, unique=True)
    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    value = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    duration_days = models.PositiveIntegerField(default=30)  # used for free_month
    max_uses = models.PositiveIntegerField(default=100)
    uses = models.PositiveIntegerField(default=0)
    start_date = models.DateTimeField(default=timezone.now)
    end_date = models.DateTimeField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True, blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, blank=True, null=True)

    def __str__(self):
        return self.code

    def is_valid(self):
        now = timezone.now()
        if not self.is_active:
            return False
        if self.start_date and now < self.start_date:
            return False
        if self.end_date and now > self.end_date:
            return False
        if self.uses >= self.max_uses:
            return False
        return True


class CouponRedemption(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    coupon = models.ForeignKey(Coupon, on_delete=models.CASCADE, related_name='redemptions')
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='coupon_redemptions')
    subscription = models.ForeignKey('Subscription', on_delete=models.CASCADE, related_name='coupon_redemptions', null=True, blank=True)
    used_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.organization} - {self.coupon.code}"


class Subscription(models.Model):
    PROVIDER_CHOICES = (
        ("bachs", "Bachs"),
        ("stripe", "Stripe"),
        ("paystack", "Paystack"),
        ("squadco", "SquadCo"),
    )
    CURRENCY_CHOICES = (
        ("USD", "USD"),
        ("NGN", "NGN"),
    )
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='subscriptions', blank=True, null=True)
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, blank=True, null=True)
    provider = models.CharField(max_length=20, choices=PROVIDER_CHOICES, blank=True, null=True)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, blank=True, null=True)
    start_date = models.DateTimeField(default=timezone.now)
    end_date = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    expiry_email_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, blank=True, null=True)

    def __str__(self):
        return f"{self.organization} - {self.plan}"
    
    class Meta:
        constraints = [
            UniqueConstraint(
                fields=['organization'],
                condition=Q(is_active=True),
                name="unique_active_subscription_per_org"
            )
        ]
    
    def save(self, *args, **kwargs):
        if self.is_active:
            # Deactivate all other subscriptions for this organization
            Subscription.objects.filter(
                organization=self.organization,
                is_active=True
            ).exclude(id=self.id).update(is_active=False)
        super().save(*args, **kwargs)
    

class Payment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, blank=True, null=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal('0.00'))])
    currency = models.CharField(max_length=10, default='NGN')
    payment_method = models.CharField(max_length=100)
    transaction_id = models.CharField(max_length=255, unique=True)
    gateway_reference = models.CharField(max_length=255, blank=True, null=True, db_index=True)
    STATUS_CHOICES = [
    ('pending', 'Pending'),
    ('completed', 'Completed'),
    ('failed', 'Failed'),
    ]
    payment_status = models.CharField(max_length=100, choices=STATUS_CHOICES, default='pending', blank=True, null=True)
    coupon = models.ForeignKey('Coupon', on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            CheckConstraint(check=Q(amount__gte=Decimal('0.00')), name='payment_amount_non_negative'),
        ]

    def __str__(self):
        return f"{self.subscription.organization.name} - {self.currency} {self.amount}"


class PaymentGatewayConfig(models.Model):
    GATEWAY_CHOICES = [
        ('bachs',       'Bachs'),
        ('squadco',     'SquadCo'),
        ('paystack',    'Paystack'),
        ('monnify',     'Monnify'),
        ('stripe',      'Stripe'),
        ('flutterwave', 'Flutterwave'),
    ]

    active_gateway = models.CharField(
        max_length=20,
        choices=GATEWAY_CHOICES,
        default='bachs',
        help_text='The default payment gateway used across Subscriptions, Online Store checkouts, and Online Store withdrawals.'
    )
    minimum_withdrawal_ngn = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('500.00'),
        help_text='Minimum NGN amount a merchant can withdraw in a single request.'
    )
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        'account.CustomUser', on_delete=models.SET_NULL,
        null=True, blank=True
    )

    class Meta:
        verbose_name = 'Payment Gateway Configuration'
        verbose_name_plural = 'Payment Gateway Configuration'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_active_gateway(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj.active_gateway

    @classmethod
    def get_minimum_withdrawal_ngn(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj.minimum_withdrawal_ngn

    def __str__(self):
        return f"Active Gateway: {self.get_active_gateway_display()}"


class WebhookEvent(models.Model):
    """Deduplication ledger for incoming payment/payout webhooks."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    provider = models.CharField(max_length=20, db_index=True)
    event_id = models.CharField(max_length=255, db_index=True)
    event_type = models.CharField(max_length=100, blank=True)
    payload_hash = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            UniqueConstraint(fields=['provider', 'event_id'], name='unique_webhook_event_per_provider'),
        ]

    def __str__(self):
        return f"{self.provider}:{self.event_id}"