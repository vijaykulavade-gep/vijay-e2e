-- ============================================================
-- V001__initial_schema.sql
-- Initial schema for supplier_db
-- ============================================================

-- ============================================================
-- Table: suppliers
-- ============================================================
CREATE TABLE suppliers (
    supplier_id             UNIQUEIDENTIFIER NOT NULL DEFAULT NEWID(),
    legal_name              NVARCHAR(255)    NOT NULL,
    trading_name            NVARCHAR(255)    NULL,
    tax_id                  NVARCHAR(50)     NOT NULL,
    country_of_registration NCHAR(2)         NOT NULL,
    status                  NVARCHAR(20)     NOT NULL,
    primary_contact_email   NVARCHAR(255)    NOT NULL,
    primary_contact_name    NVARCHAR(255)    NOT NULL,
    website_url             NVARCHAR(500)    NULL,
    created_at              DATETIME2        NOT NULL DEFAULT GETUTCDATE(),
    updated_at              DATETIME2        NOT NULL DEFAULT GETUTCDATE(),
    created_by              NVARCHAR(100)    NOT NULL,
    CONSTRAINT PK_suppliers PRIMARY KEY (supplier_id)
);

-- ============================================================
-- Table: supplier_compliance_documents
-- ============================================================
CREATE TABLE supplier_compliance_documents (
    document_id   UNIQUEIDENTIFIER NOT NULL DEFAULT NEWID(),
    supplier_id   UNIQUEIDENTIFIER NOT NULL,
    document_type NVARCHAR(50)     NOT NULL,
    document_url  NVARCHAR(1000)   NOT NULL,
    expiry_date   DATE             NULL,
    is_verified   BIT              NOT NULL DEFAULT 0,
    verified_by   NVARCHAR(100)    NULL,
    verified_at   DATETIME2        NULL,
    uploaded_at   DATETIME2        NOT NULL DEFAULT GETUTCDATE(),
    CONSTRAINT PK_supplier_compliance_documents PRIMARY KEY (document_id),
    CONSTRAINT FK_docs_supplier FOREIGN KEY (supplier_id)
        REFERENCES suppliers (supplier_id) ON DELETE CASCADE
);

-- ============================================================
-- Table: supplier_categories
-- ============================================================
CREATE TABLE supplier_categories (
    mapping_id    UNIQUEIDENTIFIER NOT NULL DEFAULT NEWID(),
    supplier_id   UNIQUEIDENTIFIER NOT NULL,
    category_code NVARCHAR(50)     NOT NULL,
    category_name NVARCHAR(255)    NOT NULL,
    is_primary    BIT              NOT NULL DEFAULT 0,
    added_at      DATETIME2        NOT NULL DEFAULT GETUTCDATE(),
    CONSTRAINT PK_supplier_categories PRIMARY KEY (mapping_id),
    CONSTRAINT FK_categories_supplier FOREIGN KEY (supplier_id)
        REFERENCES suppliers (supplier_id) ON DELETE CASCADE
);

-- ============================================================
-- Table: supplier_banking_info
-- ============================================================
CREATE TABLE supplier_banking_info (
    banking_id                UNIQUEIDENTIFIER NOT NULL DEFAULT NEWID(),
    supplier_id               UNIQUEIDENTIFIER NOT NULL,
    bank_name                 NVARCHAR(255)    NOT NULL,
    account_number_encrypted  NVARCHAR(500)    NOT NULL,
    routing_number_encrypted  NVARCHAR(500)    NOT NULL,
    swift_code                NVARCHAR(20)     NULL,
    currency                  NCHAR(3)         NOT NULL,
    created_at                DATETIME2        NOT NULL DEFAULT GETUTCDATE(),
    CONSTRAINT PK_supplier_banking_info PRIMARY KEY (banking_id),
    CONSTRAINT FK_banking_supplier FOREIGN KEY (supplier_id)
        REFERENCES suppliers (supplier_id) ON DELETE CASCADE
);

-- ============================================================
-- Table: supplier_audit_log
-- ============================================================
CREATE TABLE supplier_audit_log (
    log_id         UNIQUEIDENTIFIER NOT NULL DEFAULT NEWID(),
    supplier_id    UNIQUEIDENTIFIER NOT NULL,
    action         NVARCHAR(100)    NOT NULL,
    old_value      NVARCHAR(MAX)    NULL,
    new_value      NVARCHAR(MAX)    NULL,
    performed_by   NVARCHAR(100)    NOT NULL,
    performed_at   DATETIME2        NOT NULL DEFAULT GETUTCDATE(),
    correlation_id NVARCHAR(100)    NULL,
    CONSTRAINT PK_supplier_audit_log PRIMARY KEY (log_id),
    CONSTRAINT FK_audit_supplier FOREIGN KEY (supplier_id)
        REFERENCES suppliers (supplier_id) ON DELETE CASCADE
);

-- ============================================================
-- Indexes: suppliers
-- ============================================================
CREATE UNIQUE NONCLUSTERED INDEX IX_suppliers_tax_id
    ON suppliers (tax_id);

CREATE UNIQUE NONCLUSTERED INDEX IX_suppliers_email
    ON suppliers (primary_contact_email);

CREATE NONCLUSTERED INDEX IX_suppliers_status
    ON suppliers (status);

CREATE NONCLUSTERED INDEX IX_suppliers_country
    ON suppliers (country_of_registration);

-- ============================================================
-- Indexes: supplier_compliance_documents
-- ============================================================
CREATE NONCLUSTERED INDEX IX_docs_supplier
    ON supplier_compliance_documents (supplier_id, document_type, uploaded_at DESC);

-- Filtered index: only verified docs matter for expiry checks
CREATE NONCLUSTERED INDEX IX_docs_expiry
    ON supplier_compliance_documents (expiry_date)
    WHERE is_verified = 1;

-- ============================================================
-- Indexes: supplier_categories
-- ============================================================
CREATE NONCLUSTERED INDEX IX_categories_supplier
    ON supplier_categories (supplier_id);

CREATE NONCLUSTERED INDEX IX_categories_code
    ON supplier_categories (category_code);

-- ============================================================
-- Indexes: supplier_banking_info
-- ============================================================
CREATE UNIQUE NONCLUSTERED INDEX IX_banking_supplier
    ON supplier_banking_info (supplier_id);

-- ============================================================
-- Indexes: supplier_audit_log
-- ============================================================
CREATE NONCLUSTERED INDEX IX_audit_supplier
    ON supplier_audit_log (supplier_id, performed_at DESC);

CREATE NONCLUSTERED INDEX IX_audit_correlation
    ON supplier_audit_log (correlation_id);
