from django.db import migrations


def drop_orphaned_variation_columns(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        statements = [
            'ALTER TABLE ims_invoiceitem DROP COLUMN IF EXISTS variation_name;',
            'ALTER TABLE ims_invoiceitem DROP COLUMN IF EXISTS variation_id;',
            'ALTER TABLE ims_salesitem DROP COLUMN IF EXISTS variation_name;',
            'ALTER TABLE ims_salesitem DROP COLUMN IF EXISTS variation_id;',
        ]
        for sql in statements:
            schema_editor.execute(sql)


class Migration(migrations.Migration):

    dependencies = [
        ('ims', '0023_invoice_special_preorder_fields'),
    ]

    operations = [
        migrations.RunPython(drop_orphaned_variation_columns, migrations.RunPython.noop),
    ]
