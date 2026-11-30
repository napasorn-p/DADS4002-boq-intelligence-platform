# ER Diagram - BOQ Intelligence Platform

Source of truth: `schema.sql`. Workbench model: `docs/boq_model.mwb`. Exported picture: `docs/er_diagram.png`.

![ER diagram](er_diagram.png)

```mermaid
erDiagram
    MASTER_PRODUCT ||--|{ MATERIAL_PRICES_LONG : "store prices (product_id)"
    MASTER_PRODUCT ||--|{ TPSO_PRICE : "TPSO monthly prices (product_id)"
    USER_INPUT_BATCH ||--o{ USER_INPUT_LINE : "has lines (deleted together)"
    MASTER_PRODUCT |o--o{ USER_INPUT_LINE : "linked product (optional)"

    MASTER_PRODUCT {
        int product_id PK "e.g. 20000001"
        enum source "TPSO or RETAIL"
        int item_id "store material"
        char commodity_code
        varchar category
        varchar product_name "unique per source"
        varchar unit
        decimal quantity
    }
    TPSO_PRICE {
        int product_id PK, FK
        tinyint type PK
        varchar typeName
        varchar commodityCode
        varchar commodityNameTH
        varchar unitName
        tinyint curMonth PK
        smallint curYear PK
        decimal priceCur
        decimal priceVAT
        datetime createdAt
    }
    MATERIAL_PRICES_LONG {
        int product_id PK, FK
        int item_id
        varchar category
        varchar item_name
        varchar unit
        decimal quantity
        varchar store_name PK
        decimal price
        varchar availability
        varchar price_basis
        varchar note
        char price_period
        date retrieved_date
    }
    USER_INPUT_BATCH {
        int batch_id PK
        enum input_method "manual or csv"
        varchar project_name
        varchar file_name "required when csv"
        varchar created_by
        datetime created_at
        int total_rows
        int error_rows
        enum status
    }
    USER_INPUT_LINE {
        int line_id PK
        int batch_id FK
        int line_no "unique within batch"
        int product_id FK "optional"
        enum link_method "auto/code/search/suggestion/manual, optional"
        varchar item_name
        varchar unit
        decimal quantity "> 0"
        decimal unit_price ">= 0 or empty"
        varchar note
    }
```

Star schema for prices: `master_product` is the **dimension** (one row per product: one per store material, e.g. เสาเข็มไอ I-22 = `20000001`, and one per TPSO `commodityNameTH`). `material_prices_long` (one row per store price) and `tpso_price` (one row per TPSO monthly price) are **fact** tables; each row points to its product with `product_id` (1 product : N prices) and has no id of its own: its key is the product plus the store (`product_id`, `store_name`), or plus the area and month (`product_id`, `type`, `curYear`, `curMonth`). `user_input_line` holds the BOQ lines users enter in the GUI (`app_gui.py`), by hand or from CSV; users may create, edit and delete batches and lines, while the price tables stay read-only for them. `product_id` optionally links a line to a product (non-identifying, may be empty); the program then compares every price of that product. `link_method` records how the line was linked (auto name match on upload, commodity code, search box, confirmed suggestion, or manual); Insight 3 uses it.

Workbench: `master_product` → `material_prices_long` and → `tpso_price` are 1:n **identifying** (solid line, `product_id` is part of the key); `user_input_batch` → `user_input_line` and `master_product` → `user_input_line` are 1:n non-identifying (dashed). `user_input_line.batch_id` → `user_input_batch` is ON DELETE CASCADE with unique (`batch_id`, `line_no`).

> `boq_model.mwb` (2026-11-30, with `user_input_line.link_method`): open diagram **EER Diagram4** (schema `boq_intelligence`, the five tables above). The file also keeps the older schemas `mydb` / `new_schema_1test` and diagrams "EER Diagram", "EER Diagram1" to "EER Diagram3" from earlier layouts; they are not used.
> `er_diagram.png` is EER Diagram4 (2026-11-30, with `link_method`).
