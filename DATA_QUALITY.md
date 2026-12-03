# Data Quality Rules

## 1. Purpose

This document defines the data cleaning rules, validation checks, and failure-handling policies for the E-Commerce Order & Delivery Analytics Pipeline.

The Raw Layer must remain unchanged. All cleaning and transformations must be performed on a separate Clean Layer.

## 2. Primary Key Rules

| Table | Primary Key | Rule |
|---|---|---|
| customers | customer_id | Must be unique and not NULL |
| orders | order_id | Must be unique and not NULL |
| products | product_id | Must be unique and not NULL |
| order_items | order_id, order_item_id | Composite key must be unique and not NULL |
| category_translation | product_category_name | Must be unique and not NULL |

**Failure policy:** Stop the pipeline if duplicate or NULL primary keys are found.

## 3. Foreign Key Rules

| Child Table | Column | Parent Table | Column |
|---|---|---|---|
| orders | customer_id | customers | customer_id |
| order_items | order_id | orders | order_id |
| order_items | product_id | products | product_id |

**Failure policy:** Stop the pipeline if orphan records are found in these core relationships.

Product categories are optional. Missing categories and categories without translations must be preserved and reported as warnings.

## 4. Missing Values

| Table | Column(s) | Observed Missing Rows | Policy |
|---|---|---:|---|
| orders | order_approved_at | 160 | Preserve NULL |
| orders | order_delivered_carrier_date | 1,783 | Preserve NULL |
| orders | order_delivered_customer_date | 2,965 | Preserve NULL |
| products | product_category_name | 610 | Preserve NULL |
| products | product_name_lenght | 610 | Preserve NULL |
| products | product_description_lenght | 610 | Preserve NULL |
| products | product_photos_qty | 610 | Preserve NULL |
| products | product_weight_g | 2 | Preserve NULL |
| products | product_length_cm | 2 | Preserve NULL |
| products | product_height_cm | 2 | Preserve NULL |
| products | product_width_cm | 2 | Preserve NULL |

Missing order timestamps may be legitimate depending on the order status. They must not be filled with guessed dates.

## 5. Category Rules

- 610 products have NULL categories.
- 13 products have categories without matching translations:
  - pc_gamer: 3 products.
  - portateis_cozinha_e_preparadores_de_alimentos: 10 products.
- Preserve all affected products.
- Use the original category when an English translation is unavailable.
- Use "Unclassified" only as a presentation label for NULL categories.

## 6. Numeric Validation

| Column | Observed Issue | Policy |
|---|---|---|
| order_items.price | No invalid values | Must be greater than zero |
| order_items.freight_value | 383 zero values | Zero is allowed; negative values are invalid |
| products.product_weight_g | 4 zero, 2 NULL | Preserve and flag zero/NULL values |
| Product dimensions | 2 NULL rows per dimension | Preserve NULL values; negative values are invalid |

Do not invent or estimate missing product measurements.

## 7. Timestamp Chronology

The following chronology rules apply:

- Purchase timestamp must not be after approval timestamp when both exist.
- Approval timestamp should not be after carrier delivery timestamp when both exist.
- Carrier delivery timestamp should not be after customer delivery timestamp when both exist.

Observed anomalies:
- 1,359 orders have approval timestamps after carrier timestamps.
- 23 orders have carrier timestamps after customer delivery timestamps.
- No purchase-after-approval violations were observed.

**Policy:**
- Preserve the original timestamps.
- Flag chronology violations.
- Exclude chronology-invalid records from delivery-duration calculations.
- Do not delete affected orders from the Clean Layer.

## 8. Duplicate Records

- Primary key duplicates are not allowed.
- Exact duplicate records should be reported and investigated.
- Do not silently remove records without documenting the reason.

## 9. Raw vs Clean Traceability

- Raw data must never be modified by the cleaning process.
- Record input and output row counts for every dataset.
- Preserve valid business records, including records with non-critical missing values.
- Every cleaning run must be reproducible.

## 10. Failure Handling

The pipeline must stop immediately when a critical validation fails.

Critical failures:
- Missing required files or columns.
- Invalid primary keys.
- Duplicate primary keys.
- Core foreign key violations.
- Negative prices or freight values.
- Invalid required data types.

Warnings:
- Missing optional values.
- Missing or untranslated product categories.
- Zero product weight.
- Invalid timestamp chronology.

All failures and warnings must be logged clearly.

## 11. Current Baseline

Total raw rows across the five datasets: **344,554**

| Dataset | Raw Rows |
|---|---:|
| customers | 99,441 |
| orders | 99,441 |
| order_items | 112,650 |
| products | 32,951 |
| category_translation | 71 |

These counts represent the observed baseline and should be checked again during each pipeline run.
