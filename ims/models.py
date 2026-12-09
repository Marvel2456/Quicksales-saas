from datetime import date
from django.db import models
from account.models import Organization, Branch, CustomUser
from simple_history.models import HistoricalRecords
import uuid


# Create your models here.
class Category(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    category_name = models.CharField(max_length=200)
    last_updated = models.DateField(auto_now=True,)
    date_created = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name_plural = "categories"
        constraints = [
            models.UniqueConstraint(fields=["organization", "branch", "category_name"], name="unique_category_per_org_branch"),
        ]
        indexes = [
            models.Index(fields=['organization', '-date_created']),
        ]
    
    def __str__(self):
        return self.category_name

class Product(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    product_name = models.CharField(max_length=150, blank=True, null=True, db_index=True)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, db_index=True)
    brand = models.CharField(max_length=150, blank=True, null=True)
    product_code = models.CharField(max_length=100, db_index=True)
    batch_no = models.CharField(max_length=20, blank=True, null=True)
    unit = models.CharField(max_length=50, blank=True, null=True)
    updated_at = models.DateField(auto_now=True,)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    profit = models.FloatField(blank=True, null=True)
    image = models.ImageField(upload_to='product_images/', blank=True, null=True, help_text="Primary product image for online store display")
    image_detail = models.ImageField(upload_to='product_images/', blank=True, null=True, help_text="Additional detail / angle image for online store display")
    image_extra = models.ImageField(upload_to='product_images/', blank=True, null=True, help_text="Extra detail / angle image for online store display")
    variation = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Optional variation details, e.g. 'Black, White, Red' or 'Size: M'",
    )
    supplier_emails = models.TextField(blank=True, null=True, help_text="Optional comma-separated vendor point-of-contact emails")
    
    def __str__(self):
        return self.product_name or 'Unnamed Product'

    @property
    def variation_options(self):
        """Return a list of selectable options when variation contains comma-separated values."""
        if not self.variation or ',' not in self.variation:
            return []
        return [opt.strip() for opt in self.variation.split(',') if opt.strip()]

    @property
    def supplier_email_list(self):
        if not self.supplier_emails:
            return []
        return [e.strip() for e in self.supplier_emails.replace(';', ',').split(',') if e.strip()]

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["organization", "branch", "product_name"], name="unique_product_per_org_branch"),
        ]
        indexes = [
            models.Index(fields=['organization', 'category']),
            models.Index(fields=['product_code']),
        ]

class Inventory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, db_index=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='products', db_index=True)
    quantity = models.IntegerField(default=0)
    quantity_available = models.IntegerField(default=0)
    reorder_level = models.IntegerField(default=0, blank=True, null=False)
    choices = (
        ('Available', 'Item is currently available'),
        ('Restocking', 'Currently out of stock'),
    )
    status = models.CharField(max_length=20, choices=choices, default="Available", blank=True, null=True, db_index=True)
    cost_price = models.FloatField(blank=True, null=True)
    sale_price = models.FloatField(blank=True, null=True)
    quantity_restocked = models.IntegerField(default=0, blank=True, null=True)
    count = models.IntegerField(default=None, blank=True, null=True)
    store = models.IntegerField(default=0)
    sold = models.IntegerField(default=0, blank=True, null=True)
    variance = models.IntegerField(default=0)
    available = models.IntegerField(default=0, blank=True, null=True)
    variation_quantities = models.JSONField(
        default=dict,
        blank=True,
        help_text="Optional per-variation stock counts, e.g. {'Black': 5, 'White': 3}",
    )
    last_updated = models.DateField(auto_now=True,)
    date_created = models.DateTimeField(auto_now_add=True, db_index=True)
    history = HistoricalRecords()

    class Meta:
        verbose_name_plural = "inventories"
        indexes = [
            models.Index(fields=['organization', 'branch']),
            models.Index(fields=['product', 'branch']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return self.product.product_name

    @property
    def store_quantity(self):
        # Only count items from OPEN (incomplete, non-cancelled) sales
        # Completed or cancelled sales should not reduce available quantity
        open_salesitems = self.salesitem_set.filter(
            sale__completed=False,
            sale__cancelled=False
        )
        store = self.quantity - sum([item.quantity for item in open_salesitems])
        return store

    @property
    def quantity_sold(self):
        # Count items from all sales (for reporting)
        salesitem = self.salesitem_set.all()
        sold = sum([item.quantity for item in salesitem])
        return sold

    @property
    def has_variation_quantities(self):
        return isinstance(self.variation_quantities, dict) and len(self.variation_quantities) > 0

    @property
    def variation_items_list(self):
        """Return list of {'name': k, 'qty': int(v)} for templates."""
        if not self.has_variation_quantities:
            return []
        return [{'name': str(k), 'qty': int(v or 0)} for k, v in self.variation_quantities.items()]

    def get_variation_stock(self, variation_name):
        """Return available stock for a specific variation (or total quantity if no per-variation counts)."""
        if self.has_variation_quantities and variation_name:
            for k, v in self.variation_quantities.items():
                if str(k).strip().lower() == str(variation_name).strip().lower():
                    return max(0, int(v or 0))
            return 0
        return max(0, int(self.quantity or 0))

    def adjust_variation_stock(self, variation_name, delta, save=True):
        """
        Adjust stock for a specific variation by delta (negative to deduct, positive to restock/restore),
        and keep total quantity/quantity_available/status in sync.
        """
        delta_int = int(delta or 0)
        if self.has_variation_quantities and variation_name:
            vq = dict(self.variation_quantities)
            matched_key = None
            target_lower = str(variation_name).strip().lower()
            for k in vq.keys():
                if str(k).strip().lower() == target_lower:
                    matched_key = k
                    break
            if matched_key is None:
                matched_key = str(variation_name).strip()
            vq[matched_key] = max(0, int(vq.get(matched_key, 0) or 0) + delta_int)
            self.variation_quantities = vq
            total = sum(max(0, int(val or 0)) for val in vq.values())
            self.quantity = total
            self.quantity_available = total
            self.status = 'Available' if total > 0 else 'Restocking'
            if save:
                self.save(update_fields=['variation_quantities', 'quantity', 'quantity_available', 'status'])
        else:
            self.quantity = max(0, int(self.quantity or 0) + delta_int)
            if self.quantity_available is not None:
                self.quantity_available = max(0, int(self.quantity_available or 0) + delta_int)
            self.status = 'Available' if self.quantity > 0 else 'Restocking'
            if save:
                self.save(update_fields=['quantity', 'quantity_available', 'status'])


class Sale(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, db_index=True)
    staff = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, blank=True, null=True, db_index=True)
    total_profit = models.FloatField(default=0, blank=True, null=True)
    final_total_price = models.FloatField(default=0, blank=True, null=True)
    discount =  models.FloatField(default=0, blank=True, null=True)
    date_added = models.DateTimeField(auto_now_add=True, blank=True, null=True, db_index=True)
    date_updated = models.DateTimeField(auto_now_add=True, blank=True, null=True)
    transaction_id = models.CharField(max_length=100, null=True, db_index=True)
    choices = (
        ('Cash', 'Cash'),
        ('Transfer', 'Transfer'),
        ('POS', 'POS'),
    )
    method = models.CharField(max_length=50, choices=choices,default="Cash", blank=True, null=True, db_index=True)
    completed = models.BooleanField(default=False, db_index=True)
    cancelled = models.BooleanField(default=False)
    history = HistoricalRecords()

    class Meta:
        indexes = [
            models.Index(fields=['organization', '-date_added']),
            models.Index(fields=['branch', 'completed']),
            models.Index(fields=['staff', '-date_added']),
            models.Index(fields=['method', '-date_added']),
        ]

    def __str__(self):
        return str(self.transaction_id)

    @property
    def get_cart_total(self):
        salesitem = self.salesitem_set.all()
        total = sum([item.get_total for item in salesitem])
        return total

    @property
    def get_cart_items(self):
        salesitem = self.salesitem_set.all()
        total = sum([item.quantity for item in salesitem])
        return total

    @property
    def get_total_profit(self):
        salesitem = self.salesitem_set.all()
        profit = sum([item.get_profit for item in salesitem])
        return profit
        # display daily profits on the dashboard and on the sales page
        #time based welcome greeting with javascript

    @property
    def sales_rep_name(self):
        if self.staff:
            return self.staff.first_name or self.staff.get_full_name() or self.staff.email
        return "Online"

    @property
    def get_total_cost_price(self):
        salesitem = self.salesitem_set.all()
        cost_price = sum([item.get_cost_total for item in salesitem])
        return cost_price


class SalesItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, db_index=True)
    inventory = models.ForeignKey(Inventory, on_delete=models.SET_NULL, blank=True, null=True, db_index=True)
    selected_variation = models.CharField(max_length=120, blank=True, default='')
    sale = models.ForeignKey(Sale, on_delete=models.SET_NULL, blank=True, null=True, db_index=True)
    total = models.FloatField(default=0)
    cost_total = models.FloatField(default=0)
    quantity = models.IntegerField(default=0, blank=True, null=True)
    last_updated = models.DateTimeField(auto_now=True, blank=True, null=True)
    history = HistoricalRecords()

    class Meta:
        indexes = [
            models.Index(fields=['sale', '-last_updated']),
            models.Index(fields=['organization', 'branch']),
        ]
    
    def __str__(self):
        return str(self.inventory)
    
    @property
    def get_total(self):
        total = self.inventory.sale_price * self.quantity
        return total

    @property
    def get_cost_total(self):
        total = self.inventory.cost_price * self.quantity
        return total

    @property
    def get_profit(self):
        profit = self.get_total - self.get_cost_total
        return profit

class OfflineSaleTemp(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    temp_id = models.CharField(max_length=100, unique=True, db_index=True)
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    date_synced = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['temp_id']),
        ]

    def __str__(self):
        return f"Temp ID: {self.temp_id} -> Sale: {self.sale_id}"

class Supplier(models.Model):
    supplier_name = models.CharField(max_length=250, blank=True, null=True)
    supplier_number = models.CharField(max_length=100, blank=True, null=True)
    supplies = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.supplier_name

class ErrorTicket(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    staff = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, blank=True, null=True, related_name='error_tickets_created', db_index=True)
    assigned_to = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, blank=True, null=True, related_name='error_tickets_assigned', db_index=True)
    title = models.CharField(max_length=150, blank=True, null=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    description = models.TextField(blank=True, null=True)
    choices = (
        ('Pending', 'Pending'),
        ('Seen', 'Seen'),
    )
    status = models.CharField(max_length=50, choices=choices,default="Pending", blank=True, null=True, db_index=True)
    date_added = models.DateTimeField(auto_now_add=True, blank=True, null=True, db_index=True)
    date_updated = models.DateTimeField(auto_now=True, blank=True, null=True)

    class Meta:
        indexes = [
            models.Index(fields=['organization', 'status']),
            models.Index(fields=['assigned_to', '-date_added']),
        ]

    def __str__(self):
        return str(self.title)


class TicketComment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, unique=True, editable=False)
    ticket = models.ForeignKey(ErrorTicket, on_delete=models.CASCADE, related_name='comments', db_index=True)
    author = models.ForeignKey(CustomUser, on_delete=models.CASCADE, db_index=True)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=['ticket', '-created_at']),
        ]

    def __str__(self):
        return f"Comment by {self.author.email} on {self.ticket.title}"


class Invoice(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('partially_paid', 'Partially Paid (Not Completed)'),
        ('paid', 'Paid'),
        ('closed', 'Closed'),
    ]
    PAYMENT_CHOICES = [
        ('Cash', 'Cash'),
        ('Transfer', 'Transfer'),
        ('POS', 'POS'),
    ]
    PAYMENT_PLAN_CHOICES = [
        ('one_time', 'Pay Once (Full Payment)'),
        ('installment', 'Installment Payment'),
    ]
    INVOICE_TYPE_CHOICES = [
        ('standard', 'Standard Invoice'),
        ('special', 'Special / Pre-Order'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    created_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, blank=True, null=True, db_index=True)
    invoice_type = models.CharField(max_length=20, choices=INVOICE_TYPE_CHOICES, default='standard', db_index=True)
    # Customer info — typed in manually by owner on invoice creation
    customer_name = models.CharField(max_length=255, blank=True, null=True)
    customer_email = models.EmailField(blank=True, null=True)
    customer_phone = models.CharField(max_length=50, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
    payment_plan = models.CharField(max_length=20, choices=PAYMENT_PLAN_CHOICES, default='one_time')
    due_date = models.DateField(blank=True, null=True)
    total_amount = models.FloatField(default=0, blank=True, null=True)
    amount_paid = models.FloatField(default=0, blank=True, null=True)
    inventory_deducted = models.BooleanField(default=False)
    show_product_images = models.BooleanField(default=False)
    payment_method = models.CharField(max_length=50, choices=PAYMENT_CHOICES, blank=True, null=True)
    invoice_number = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    date_created = models.DateTimeField(auto_now_add=True, blank=True, null=True, db_index=True)
    date_updated = models.DateTimeField(auto_now=True, blank=True, null=True)

    class Meta:
        indexes = [
            models.Index(fields=['organization', '-date_created']),
            models.Index(fields=['branch', 'status']),
        ]

    def __str__(self):
        return f"Invoice #{self.invoice_number} - {self.customer_name}"

    @property
    def is_special(self):
        return self.invoice_type == 'special'

    @property
    def get_total(self):
        return sum(item.total or 0 for item in self.items.all())

    @property
    def effective_amount_paid(self):
        if self.status == 'paid':
            return float(self.total_amount or 0.0)
        return float(self.amount_paid or 0.0)

    @property
    def balance_due(self):
        if self.status == 'paid':
            return 0.0
        total = float(self.total_amount or 0.0)
        paid = float(self.amount_paid or 0.0)
        return max(0.0, round(total - paid, 2))

    @property
    def payment_progress_percent(self):
        if self.status == 'paid':
            return 100
        total = float(self.total_amount or 0.0)
        if total <= 0:
            return 0
        paid = float(self.amount_paid or 0.0)
        return min(100, max(0, int(round((paid / total) * 100))))


class InvoiceItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items', blank=True, null=True, db_index=True)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, blank=True, null=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, blank=True, null=True)
    inventory = models.ForeignKey(Inventory, on_delete=models.SET_NULL, blank=True, null=True, db_index=True)
    custom_product_name = models.CharField(max_length=255, blank=True, default='')
    custom_details = models.TextField(blank=True, default='')
    selected_variation = models.CharField(max_length=120, blank=True, default='')
    quantity = models.IntegerField(default=1, blank=True, null=True)
    unit_price = models.FloatField(blank=True, null=True)   # snapshot of sale_price at invoice creation
    total = models.FloatField(default=0, blank=True, null=True)
    date_created = models.DateTimeField(auto_now_add=True, blank=True, null=True)

    class Meta:
        indexes = [
            models.Index(fields=['invoice']),
        ]

    @property
    def display_name(self):
        if self.custom_product_name:
            return self.custom_product_name
        if self.inventory and self.inventory.product:
            return self.inventory.product.product_name
        return "—"

    def __str__(self):
        return f"{self.display_name} x{self.quantity}"

    def save(self, *args, **kwargs):
        if self.unit_price and self.quantity:
            self.total = self.unit_price * self.quantity
        super().save(*args, **kwargs)


class InvoicePayment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='payments', db_index=True)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, blank=True, null=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, blank=True, null=True)
    amount = models.FloatField(default=0)
    payment_method = models.CharField(max_length=50, choices=Invoice.PAYMENT_CHOICES, default='Cash')
    recorded_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    date_paid = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['date_paid']
        indexes = [
            models.Index(fields=['invoice', 'date_paid']),
        ]

    def __str__(self):
        return f"Payment of {self.amount} on {self.invoice.invoice_number}"


class InvoiceEditLog(models.Model):
    ACTION_CHOICES = [
        ('created', 'Created'),
        ('edited', 'Edited'),
        ('payment_recorded', 'Payment Recorded'),
        ('closed', 'Closed'),
        ('reopened', 'Reopened'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='edit_logs', db_index=True)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, blank=True, null=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, blank=True, null=True)
    user = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, blank=True, null=True)
    action = models.CharField(max_length=50, choices=ACTION_CHOICES, default='edited')
    summary = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['invoice', '-timestamp']),
        ]

    def __str__(self):
        user_str = self.user.email if self.user else 'System'
        return f"{self.invoice.invoice_number} - {self.action} by {user_str}"


class APIKey(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='api_keys')
    name = models.CharField(max_length=255, default='WhatsApp Bot')
    key = models.CharField(max_length=64, unique=True, db_index=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['organization', 'key']),
        ]

    def __str__(self):
        return f"{self.name} - {self.organization.name}"


class RestockRequest(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending Supply'),
        ('partially_supplied', 'Partially Supplied'),
        ('completed', 'Completed & Restocked'),
        ('cancelled', 'Cancelled'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, blank=True, null=True, db_index=True)
    requested_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, blank=True, null=True, db_index=True)
    request_number = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    supplier_name = models.CharField(max_length=255, blank=True, null=True)
    vendor_emails = models.TextField(blank=True, null=True, help_text="Optional comma-separated vendor point-of-contact emails")
    expected_date = models.DateField(blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='pending', db_index=True)
    email_sent = models.BooleanField(default=False)
    quote_submitted = models.BooleanField(default=False)
    quote_submitted_at = models.DateTimeField(blank=True, null=True)
    quote_submitted_by_name = models.CharField(max_length=255, blank=True, null=True)
    quote_submitted_by_email = models.EmailField(blank=True, null=True)
    supplier_quote_notes = models.TextField(blank=True, null=True)
    date_created = models.DateTimeField(auto_now_add=True, db_index=True)
    date_updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_created']
        indexes = [
            models.Index(fields=['organization', '-date_created']),
            models.Index(fields=['branch', 'status']),
        ]

    def __str__(self):
        return f"Restock Request #{self.request_number} ({self.branch.name if self.branch else ''})"

    @property
    def email_list(self):
        if not self.vendor_emails:
            return []
        return [e.strip() for e in self.vendor_emails.replace(';', ',').split(',') if e.strip()]


class RestockRequestItem(models.Model):
    PRICE_STATUS_CHOICES = [
        ('pending', 'Awaiting Quote'),
        ('quoted', 'Quote Received — Pending Owner Approval'),
        ('accepted', 'Accepted by Owner'),
        ('rejected', 'Rejected'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    restock_request = models.ForeignKey(RestockRequest, on_delete=models.CASCADE, related_name='items', db_index=True)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, blank=True, null=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, blank=True, null=True)
    inventory = models.ForeignKey(Inventory, on_delete=models.CASCADE, db_index=True)
    quantity_requested = models.IntegerField(default=1)
    quoted_quantity = models.IntegerField(blank=True, null=True, help_text="Available quantity indicated by supplier")
    quoted_cost_price = models.FloatField(blank=True, null=True, help_text="Unit cost price quoted by supplier")
    quoted_at = models.DateTimeField(blank=True, null=True)
    price_status = models.CharField(max_length=20, choices=PRICE_STATUS_CHOICES, default='pending')
    approved_cost_price = models.FloatField(blank=True, null=True, help_text="Cost price accepted by Owner to apply on restock")
    new_sale_price = models.FloatField(blank=True, null=True, help_text="New sale price set by Owner to apply on restock")
    price_approved_by = models.ForeignKey(
        CustomUser, on_delete=models.SET_NULL, blank=True, null=True, related_name='approved_restock_prices'
    )
    price_approved_at = models.DateTimeField(blank=True, null=True)
    quantity_supplied = models.IntegerField(default=0)
    is_supplied = models.BooleanField(default=False)
    is_restocked = models.BooleanField(default=False)
    restocked_at = models.DateTimeField(blank=True, null=True)
    restocked_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, blank=True, null=True)

    class Meta:
        indexes = [
            models.Index(fields=['restock_request']),
        ]

    def __str__(self):
        return f"{self.inventory.product.product_name} x{self.quantity_requested}"

    @property
    def default_supply_quantity(self):
        if self.quoted_quantity is not None and self.quoted_quantity > 0:
            return self.quoted_quantity
        return self.quantity_requested


