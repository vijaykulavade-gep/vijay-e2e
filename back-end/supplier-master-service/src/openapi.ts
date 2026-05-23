/* eslint-disable @typescript-eslint/no-explicit-any */

export const openApiSpec: Record<string, any> = {
  openapi: '3.0.3',
  info: {
    title: 'Supplier Master Service',
    version: '1.0.0',
    description:
      'Manages the complete supplier lifecycle: registration → compliance → approval. Single source of truth for supplier identity and sourcing eligibility.',
    contact: { email: 'platform-team@procurement.internal' },
  },
  servers: [
    { url: '/api/v1', description: 'Current version' },
  ],
  security: [{ bearerAuth: [] }],
  components: {
    securitySchemes: {
      bearerAuth: {
        type: 'http',
        scheme: 'bearer',
        bearerFormat: 'JWT',
      },
      internalApiKey: {
        type: 'apiKey',
        in: 'header',
        name: 'X-Internal-Api-Key',
      },
    },
    parameters: {
      supplierId: {
        name: 'id',
        in: 'path',
        required: true,
        schema: { type: 'string', format: 'uuid' },
        description: 'Supplier UUID',
      },
      correlationId: {
        name: 'X-Correlation-ID',
        in: 'header',
        required: false,
        schema: { type: 'string', format: 'uuid' },
        description: 'Optional trace ID; generated if omitted',
      },
    },
    schemas: {
      Meta: {
        type: 'object',
        properties: {
          correlation_id: { type: 'string', format: 'uuid' },
          timestamp: { type: 'string', format: 'date-time' },
        },
        required: ['correlation_id', 'timestamp'],
      },
      Pagination: {
        type: 'object',
        properties: {
          page: { type: 'integer', minimum: 1 },
          limit: { type: 'integer', minimum: 1, maximum: 100 },
          total: { type: 'integer', minimum: 0 },
          total_pages: { type: 'integer', minimum: 0 },
        },
        required: ['page', 'limit', 'total', 'total_pages'],
      },
      ErrorDetail: {
        type: 'object',
        properties: {
          field: { type: 'string' },
          message: { type: 'string' },
        },
        required: ['field', 'message'],
      },
      ErrorResponse: {
        type: 'object',
        properties: {
          error: {
            type: 'object',
            properties: {
              code: { type: 'string' },
              message: { type: 'string' },
              details: {
                type: 'array',
                items: { $ref: '#/components/schemas/ErrorDetail' },
              },
            },
            required: ['code', 'message'],
          },
          meta: { $ref: '#/components/schemas/Meta' },
        },
        required: ['error', 'meta'],
      },
      SupplierStatus: {
        type: 'string',
        enum: ['PENDING', 'UNDER_REVIEW', 'APPROVED', 'REJECTED', 'SUSPENDED'],
      },
      Supplier: {
        type: 'object',
        properties: {
          id: { type: 'string', format: 'uuid' },
          legal_name: { type: 'string' },
          trade_name: { type: 'string', nullable: true },
          tax_id: { type: 'string' },
          country_of_registration: { type: 'string', minLength: 2, maxLength: 2 },
          business_type: { type: 'string' },
          contact_email: { type: 'string', format: 'email' },
          contact_phone: { type: 'string', nullable: true },
          website_url: { type: 'string', format: 'uri', nullable: true },
          status: { $ref: '#/components/schemas/SupplierStatus' },
          registered_by: { type: 'string', format: 'uuid' },
          tenant_id: { type: 'string', format: 'uuid' },
          created_at: { type: 'string', format: 'date-time' },
          updated_at: { type: 'string', format: 'date-time' },
        },
        required: ['id', 'legal_name', 'tax_id', 'country_of_registration', 'business_type', 'contact_email', 'status', 'registered_by', 'tenant_id', 'created_at', 'updated_at'],
      },
      RegisterSupplierRequest: {
        type: 'object',
        properties: {
          legal_name: { type: 'string', minLength: 1, maxLength: 255 },
          trade_name: { type: 'string', maxLength: 255, nullable: true },
          tax_id: { type: 'string', minLength: 1, maxLength: 50 },
          country_of_registration: { type: 'string', minLength: 2, maxLength: 2 },
          business_type: { type: 'string', enum: ['CORPORATION', 'LLC', 'PARTNERSHIP', 'SOLE_PROPRIETOR', 'NON_PROFIT', 'GOVERNMENT'] },
          contact_email: { type: 'string', format: 'email' },
          contact_phone: { type: 'string', nullable: true },
          website_url: { type: 'string', format: 'uri', nullable: true },
        },
        required: ['legal_name', 'tax_id', 'country_of_registration', 'business_type', 'contact_email'],
      },
      UpdateSupplierRequest: {
        type: 'object',
        properties: {
          legal_name: { type: 'string', minLength: 1, maxLength: 255 },
          trade_name: { type: 'string', maxLength: 255, nullable: true },
          contact_email: { type: 'string', format: 'email' },
          contact_phone: { type: 'string', nullable: true },
          website_url: { type: 'string', format: 'uri', nullable: true },
        },
        minProperties: 1,
      },
      UpdateStatusRequest: {
        type: 'object',
        properties: {
          status: { $ref: '#/components/schemas/SupplierStatus' },
          reason: { type: 'string', maxLength: 500 },
        },
        required: ['status'],
      },
      ComplianceDocument: {
        type: 'object',
        properties: {
          id: { type: 'string', format: 'uuid' },
          supplier_id: { type: 'string', format: 'uuid' },
          document_type: { type: 'string', enum: ['TAX_CERT', 'INSURANCE', 'BANK_LETTER', 'ISO_CERT', 'FINANCIAL_STATEMENT'] },
          file_name: { type: 'string' },
          file_size_bytes: { type: 'integer' },
          mime_type: { type: 'string' },
          storage_key: { type: 'string' },
          expiry_date: { type: 'string', format: 'date', nullable: true },
          is_verified: { type: 'boolean' },
          verified_by: { type: 'string', format: 'uuid', nullable: true },
          verified_at: { type: 'string', format: 'date-time', nullable: true },
          uploaded_by: { type: 'string', format: 'uuid' },
          uploaded_at: { type: 'string', format: 'date-time' },
        },
        required: ['id', 'supplier_id', 'document_type', 'file_name', 'file_size_bytes', 'mime_type', 'storage_key', 'is_verified', 'uploaded_by', 'uploaded_at'],
      },
      UploadDocumentRequest: {
        type: 'object',
        properties: {
          document_type: { type: 'string', enum: ['TAX_CERT', 'INSURANCE', 'BANK_LETTER', 'ISO_CERT', 'FINANCIAL_STATEMENT'] },
          file_name: { type: 'string', minLength: 1, maxLength: 255 },
          file_size_bytes: { type: 'integer', minimum: 1 },
          mime_type: { type: 'string', minLength: 1 },
          storage_key: { type: 'string', minLength: 1 },
          expiry_date: { type: 'string', format: 'date', nullable: true },
        },
        required: ['document_type', 'file_name', 'file_size_bytes', 'mime_type', 'storage_key'],
      },
      CategoryMapping: {
        type: 'object',
        properties: {
          id: { type: 'string', format: 'uuid' },
          supplier_id: { type: 'string', format: 'uuid' },
          category_code: { type: 'string' },
          category_name: { type: 'string' },
          is_primary: { type: 'boolean' },
          added_by: { type: 'string', format: 'uuid' },
          added_at: { type: 'string', format: 'date-time' },
        },
        required: ['id', 'supplier_id', 'category_code', 'category_name', 'is_primary', 'added_by', 'added_at'],
      },
      AddCategoryRequest: {
        type: 'object',
        properties: {
          category_code: { type: 'string', minLength: 1, maxLength: 50 },
          category_name: { type: 'string', minLength: 1, maxLength: 255 },
          is_primary: { type: 'boolean', default: false },
        },
        required: ['category_code', 'category_name'],
      },
      BankingInfo: {
        type: 'object',
        properties: {
          id: { type: 'string', format: 'uuid' },
          supplier_id: { type: 'string', format: 'uuid' },
          bank_name: { type: 'string' },
          account_number: { type: 'string', description: 'Masked — last 4 digits only' },
          routing_number: { type: 'string', description: 'Masked — last 4 digits only' },
          currency: { type: 'string', minLength: 3, maxLength: 3 },
          created_at: { type: 'string', format: 'date-time' },
          updated_at: { type: 'string', format: 'date-time' },
        },
        required: ['id', 'supplier_id', 'bank_name', 'account_number', 'routing_number', 'currency', 'created_at', 'updated_at'],
      },
      SaveBankingRequest: {
        type: 'object',
        properties: {
          bank_name: { type: 'string', minLength: 1, maxLength: 255 },
          account_number: { type: 'string', minLength: 1, maxLength: 50 },
          routing_number: { type: 'string', minLength: 1, maxLength: 50 },
          currency: { type: 'string', minLength: 3, maxLength: 3 },
        },
        required: ['bank_name', 'account_number', 'routing_number', 'currency'],
      },
      EligibilityResponse: {
        type: 'object',
        properties: {
          supplier_id: { type: 'string', format: 'uuid' },
          is_eligible: { type: 'boolean' },
          reasons: {
            type: 'array',
            items: { type: 'string' },
            description: 'Blocking reasons when not eligible',
          },
          checked_at: { type: 'string', format: 'date-time' },
          categories: {
            type: 'array',
            items: {
              type: 'object',
              properties: {
                category_code: { type: 'string' },
                category_name: { type: 'string' },
                is_primary: { type: 'boolean' },
              },
            },
          },
        },
        required: ['supplier_id', 'is_eligible', 'reasons', 'checked_at'],
      },
    },
    responses: {
      Unauthorized: {
        description: 'Missing or invalid JWT',
        content: { 'application/json': { schema: { $ref: '#/components/schemas/ErrorResponse' } } },
      },
      Forbidden: {
        description: 'Insufficient role or ownership check failed',
        content: { 'application/json': { schema: { $ref: '#/components/schemas/ErrorResponse' } } },
      },
      NotFound: {
        description: 'Resource not found',
        content: { 'application/json': { schema: { $ref: '#/components/schemas/ErrorResponse' } } },
      },
      Conflict: {
        description: 'Duplicate resource',
        content: { 'application/json': { schema: { $ref: '#/components/schemas/ErrorResponse' } } },
      },
      UnprocessableEntity: {
        description: 'Business rule violation (e.g. invalid status transition)',
        content: { 'application/json': { schema: { $ref: '#/components/schemas/ErrorResponse' } } },
      },
      TooManyRequests: {
        description: 'Rate limit exceeded',
        content: { 'application/json': { schema: { $ref: '#/components/schemas/ErrorResponse' } } },
      },
      InternalServerError: {
        description: 'Unexpected server error',
        content: { 'application/json': { schema: { $ref: '#/components/schemas/ErrorResponse' } } },
      },
    },
  },
  paths: {
    '/health/live': {
      get: {
        tags: ['Health'],
        summary: 'Liveness probe',
        security: [],
        responses: {
          200: {
            description: 'Service is alive',
            content: { 'application/json': { schema: { type: 'object', properties: { status: { type: 'string' }, timestamp: { type: 'string', format: 'date-time' } } } } },
          },
        },
      },
    },
    '/health/ready': {
      get: {
        tags: ['Health'],
        summary: 'Readiness probe — checks DB connectivity',
        security: [],
        responses: {
          200: { description: 'Service is ready' },
          503: { description: 'Service not ready (DB unreachable)' },
        },
      },
    },
    '/suppliers': {
      post: {
        tags: ['Suppliers'],
        summary: 'Register a new supplier',
        parameters: [{ $ref: '#/components/parameters/correlationId' }],
        requestBody: {
          required: true,
          content: { 'application/json': { schema: { $ref: '#/components/schemas/RegisterSupplierRequest' } } },
        },
        responses: {
          201: {
            description: 'Supplier registered',
            content: { 'application/json': { schema: { type: 'object', properties: { data: { $ref: '#/components/schemas/Supplier' }, meta: { $ref: '#/components/schemas/Meta' } } } } },
          },
          400: { $ref: '#/components/responses/Conflict' },
          401: { $ref: '#/components/responses/Unauthorized' },
          409: { $ref: '#/components/responses/Conflict' },
          422: { $ref: '#/components/responses/UnprocessableEntity' },
          429: { $ref: '#/components/responses/TooManyRequests' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
      get: {
        tags: ['Suppliers'],
        summary: 'List suppliers (admin, buyer)',
        parameters: [
          { $ref: '#/components/parameters/correlationId' },
          { name: 'page', in: 'query', schema: { type: 'integer', default: 1, minimum: 1 } },
          { name: 'limit', in: 'query', schema: { type: 'integer', default: 20, minimum: 1, maximum: 100 } },
          { name: 'status', in: 'query', schema: { $ref: '#/components/schemas/SupplierStatus' } },
          { name: 'search', in: 'query', schema: { type: 'string' }, description: 'Full-text search on legal_name or tax_id' },
        ],
        responses: {
          200: {
            description: 'Paginated supplier list',
            content: {
              'application/json': {
                schema: {
                  type: 'object',
                  properties: {
                    data: { type: 'array', items: { $ref: '#/components/schemas/Supplier' } },
                    pagination: { $ref: '#/components/schemas/Pagination' },
                    meta: { $ref: '#/components/schemas/Meta' },
                  },
                },
              },
            },
          },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
    },
    '/suppliers/{id}': {
      parameters: [{ $ref: '#/components/parameters/supplierId' }, { $ref: '#/components/parameters/correlationId' }],
      get: {
        tags: ['Suppliers'],
        summary: 'Get supplier profile',
        responses: {
          200: {
            description: 'Supplier profile',
            content: { 'application/json': { schema: { type: 'object', properties: { data: { $ref: '#/components/schemas/Supplier' }, meta: { $ref: '#/components/schemas/Meta' } } } } },
          },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          404: { $ref: '#/components/responses/NotFound' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
      patch: {
        tags: ['Suppliers'],
        summary: 'Update supplier profile (admin, own supplier)',
        requestBody: {
          required: true,
          content: { 'application/json': { schema: { $ref: '#/components/schemas/UpdateSupplierRequest' } } },
        },
        responses: {
          200: {
            description: 'Updated supplier profile',
            content: { 'application/json': { schema: { type: 'object', properties: { data: { $ref: '#/components/schemas/Supplier' }, meta: { $ref: '#/components/schemas/Meta' } } } } },
          },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          404: { $ref: '#/components/responses/NotFound' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
    },
    '/suppliers/{id}/status': {
      parameters: [{ $ref: '#/components/parameters/supplierId' }, { $ref: '#/components/parameters/correlationId' }],
      patch: {
        tags: ['Suppliers'],
        summary: 'Transition supplier status (admin only)',
        requestBody: {
          required: true,
          content: { 'application/json': { schema: { $ref: '#/components/schemas/UpdateStatusRequest' } } },
        },
        responses: {
          200: {
            description: 'Status updated',
            content: { 'application/json': { schema: { type: 'object', properties: { data: { $ref: '#/components/schemas/Supplier' }, meta: { $ref: '#/components/schemas/Meta' } } } } },
          },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          404: { $ref: '#/components/responses/NotFound' },
          422: { $ref: '#/components/responses/UnprocessableEntity' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
    },
    '/suppliers/{id}/documents': {
      parameters: [{ $ref: '#/components/parameters/supplierId' }, { $ref: '#/components/parameters/correlationId' }],
      post: {
        tags: ['Documents'],
        summary: 'Upload a compliance document',
        requestBody: {
          required: true,
          content: { 'application/json': { schema: { $ref: '#/components/schemas/UploadDocumentRequest' } } },
        },
        responses: {
          201: {
            description: 'Document record created',
            content: { 'application/json': { schema: { type: 'object', properties: { data: { $ref: '#/components/schemas/ComplianceDocument' }, meta: { $ref: '#/components/schemas/Meta' } } } } },
          },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          404: { $ref: '#/components/responses/NotFound' },
          429: { $ref: '#/components/responses/TooManyRequests' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
      get: {
        tags: ['Documents'],
        summary: 'List compliance documents for a supplier',
        responses: {
          200: {
            description: 'Document list',
            content: { 'application/json': { schema: { type: 'object', properties: { data: { type: 'array', items: { $ref: '#/components/schemas/ComplianceDocument' } }, meta: { $ref: '#/components/schemas/Meta' } } } } },
          },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          404: { $ref: '#/components/responses/NotFound' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
    },
    '/suppliers/{id}/documents/{documentId}/verify': {
      parameters: [{ $ref: '#/components/parameters/supplierId' }, { $ref: '#/components/parameters/correlationId' }, { name: 'documentId', in: 'path', required: true, schema: { type: 'string', format: 'uuid' } }],
      post: {
        tags: ['Documents'],
        summary: 'Verify a compliance document (admin only)',
        responses: {
          200: {
            description: 'Document verified (idempotent)',
            content: { 'application/json': { schema: { type: 'object', properties: { data: { $ref: '#/components/schemas/ComplianceDocument' }, meta: { $ref: '#/components/schemas/Meta' } } } } },
          },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          404: { $ref: '#/components/responses/NotFound' },
          409: { $ref: '#/components/responses/Conflict' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
    },
    '/suppliers/{id}/categories': {
      parameters: [{ $ref: '#/components/parameters/supplierId' }, { $ref: '#/components/parameters/correlationId' }],
      post: {
        tags: ['Categories'],
        summary: 'Add a category mapping (admin, own supplier)',
        requestBody: {
          required: true,
          content: { 'application/json': { schema: { $ref: '#/components/schemas/AddCategoryRequest' } } },
        },
        responses: {
          201: {
            description: 'Category mapping added',
            content: { 'application/json': { schema: { type: 'object', properties: { data: { $ref: '#/components/schemas/CategoryMapping' }, meta: { $ref: '#/components/schemas/Meta' } } } } },
          },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          404: { $ref: '#/components/responses/NotFound' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
      get: {
        tags: ['Categories'],
        summary: 'List category mappings (admin, buyer)',
        responses: {
          200: {
            description: 'Category list',
            content: { 'application/json': { schema: { type: 'object', properties: { data: { type: 'array', items: { $ref: '#/components/schemas/CategoryMapping' } }, meta: { $ref: '#/components/schemas/Meta' } } } } },
          },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          404: { $ref: '#/components/responses/NotFound' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
    },
    '/suppliers/{id}/categories/{mappingId}': {
      parameters: [{ $ref: '#/components/parameters/supplierId' }, { $ref: '#/components/parameters/correlationId' }, { name: 'mappingId', in: 'path', required: true, schema: { type: 'string', format: 'uuid' } }],
      delete: {
        tags: ['Categories'],
        summary: 'Remove a category mapping (admin only)',
        responses: {
          204: { description: 'Category mapping removed' },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          404: { $ref: '#/components/responses/NotFound' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
    },
    '/suppliers/{id}/banking': {
      parameters: [{ $ref: '#/components/parameters/supplierId' }, { $ref: '#/components/parameters/correlationId' }],
      post: {
        tags: ['Banking'],
        summary: 'Save banking information (admin, own supplier)',
        requestBody: {
          required: true,
          content: { 'application/json': { schema: { $ref: '#/components/schemas/SaveBankingRequest' } } },
        },
        responses: {
          201: {
            description: 'Banking info saved (upsert)',
            content: { 'application/json': { schema: { type: 'object', properties: { data: { $ref: '#/components/schemas/BankingInfo' }, meta: { $ref: '#/components/schemas/Meta' } } } } },
          },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          404: { $ref: '#/components/responses/NotFound' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
      get: {
        tags: ['Banking'],
        summary: 'Get banking information — masked values (admin, own supplier)',
        responses: {
          200: {
            description: 'Banking info (masked)',
            content: { 'application/json': { schema: { type: 'object', properties: { data: { $ref: '#/components/schemas/BankingInfo' }, meta: { $ref: '#/components/schemas/Meta' } } } } },
          },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          404: { $ref: '#/components/responses/NotFound' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
    },
    '/suppliers/{id}/eligibility': {
      parameters: [{ $ref: '#/components/parameters/supplierId' }, { $ref: '#/components/parameters/correlationId' }],
      get: {
        tags: ['Eligibility'],
        summary: 'Check sourcing eligibility — dual auth (JWT + X-Internal-Api-Key)',
        security: [{ bearerAuth: [], internalApiKey: [] }],
        responses: {
          200: {
            description: 'Eligibility result',
            content: { 'application/json': { schema: { $ref: '#/components/schemas/EligibilityResponse' } } },
          },
          401: { $ref: '#/components/responses/Unauthorized' },
          403: { $ref: '#/components/responses/Forbidden' },
          404: { $ref: '#/components/responses/NotFound' },
          429: { $ref: '#/components/responses/TooManyRequests' },
          500: { $ref: '#/components/responses/InternalServerError' },
        },
      },
    },
  },
};
