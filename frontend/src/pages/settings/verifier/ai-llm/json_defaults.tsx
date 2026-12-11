/** This file is part of Open-Capture.

 Open-Capture is free software: you can redistribute it and/or modify
 it under the terms of the GNU General Public License as published by
 the Free Software Foundation, either version 3 of the License, or
 (at your option) any later version.
 Open-Capture is distributed in the hope that it will be useful,
 but WITHOUT ANY WARRANTY; without even the implied warranty of
 MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 GNU General Public License for more details.

 You should have received a copy of the GNU General Public License
 along with Open-Capture. If not, see <https://www.gnu.org/licenses/gpl-3.0.html>.

 @dev : Nathan CHEVAL <nathan.cheval@edissyum.com> */

export const defaultPromptText: string = "Extract the following from the provided invoice text: " +
    "Supplier: name, address, postal code, city, country, VAT number, email, iban " +
    "Invoice: invoice number, order_number, quotation_number, document date, due date, currency, total excl. tax, total tax, total incl. tax, vat rate. " +
    "Line Items: description, quantity, unit price, tax rate, line total excl. tax, line total incl. tax. " +
    "If a field is missing or not applicable, set empty. " +
    "Date format: ISO 8601 (YYYY-MM-DD). " +
    "If value is iban, rib or number, remove spaces. " +
    "Currency format: 3-letter ISO currency code (e.g., EUR, USD). " +
    "VAT rate format: percentage (e.g., 20.00). " +
    "If the invoice has no VAT, set vat_amount and vat_rate to 0. " +
    "If the invoice has no line items, set line_items to an empty array. " +
    "Do not add commentary. " +
    "If it's not an invoice, respond with an empty JSON object.";

export const defaultPrompts: any = [
    {
        "role": "user",
        "content": defaultPromptText
    },
    {
        "role": "user",
        "content": "##OCR_CONTENT##",
    }
];

export const defaultInvoiceSchema: any = {
    "type": "object",
    "properties": {
        "supplier": {
            "type": "object",
            "properties": {
                "name": { "type": "string" },
                "address1": { "type": "string" },
                "postal_code": { "type": "string" },
                "city": { "type": "string" },
                "country": { "type": "string" },
                "vat_number": { "type": "string" },
                "siret": { "type": "string" },
                "siren": { "type": "string" },
                "email": { "type": "string" },
                "iban": { "type": "string" }
            },
            "required": ["name", "address1", "postal_code", "city", "country", "vat_number", "email"],
            "additionalProperties": false
        },
        "order_number": { "type": "string" },
        "invoice_number": { "type": "string" },
        "delivery_number": { "type": "string" },
        "quotation_number": { "type": "string" },
        "document_date": { "type": "string", "format": "date" },
        "document_due_date": { "type": "string", "format": "date" },
        "line_items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "reference": { "type": "string" },
                    "description": { "type": "string" },
                    "quantity": { "type": "number" },
                    "unit_price": { "type": "number" },
                    "total_price": { "type": "number" }
                },
                "required": ["description", "quantity", "unit_price", "total_price"],
                "additionalProperties": false
            }
        },
        "currency": { "type": "string" },
        "vat_rate": { "type": "number" },
        "total_ht": { "type": "number" },
        "total_ttc": { "type": "number" },
        "total_vat": { "type": "number" }
    },
    "additionalProperties": false
};

export const defaultResponseFormat: any = {
    "type": "json_schema",
    "json_schema": {
        "name": "invoice_info",
        "schema": defaultInvoiceSchema
    }
};

export const defaultJsonContent: any = {
    "mistral": {
        "temperature": 0.2,
        "max_tokens": 1000,
        "model": "mistral-small-latest",
        "messages": defaultPrompts,
        "response_format": defaultResponseFormat
    },
    "mistral_ocr": {
        "document": {
            "document_url": "##ENCODED_FILECONTENT##",
            "type": "document_url"
        },
        "document_annotation_format": defaultResponseFormat,
        "model": "mistral-ocr-2512"
    },
    "copilot": {
        "temperature": 1,
        "max_tokens": 1000,
        "model": "gpt-5-mini",
        "messages": defaultPrompts,
        "response_format": defaultResponseFormat
    },
    "gemini": {
        "contents": [
            {
                "parts": [
                    { "text": defaultPromptText },
                    { "text": "##OCR_CONTENT##" }
                ]
            }
        ],
        "generationConfig": {
            "response_mime_type": "application/json",
            "response_json_schema": defaultInvoiceSchema
        }
    },
    "claude": {
        "model": "claude-opus-5-5",
        "max_tokens": 16000,
        "output_config": {
            "effort": "medium",
            "format": {
                "type": "json_schema",
                "schema": defaultInvoiceSchema
            }
        },
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": "##ENCODED_FILECONTENT##"
                        }
                    },
                    {
                        "type": "text",
                        "text": defaultPromptText
                    }
                ]
            }
        ]
    },
    "serenia": {
        "model": "deliberations",
        "file": {
            "type": "base64",
            "media_type": "application/pdf",
            "data": "##ENCODED_FILECONTENT##"
        },
        "response_format": {
            "type": "json_schema",
            "schema": {
                "type": "object",
                "properties": {
                    "custom_1": {
                        "type": "string",
                        "description": "Deliberation number"
                    },
                    "document_date": {
                        "type": "string",
                        "format": "date",
                        "description": "Deliberation date"
                    },
                    "custom_3": {
                        "type": "string",
                        "description": "Deliberation object"
                    },
                    "custom_4": {
                        "type": "string",
                        "description": "Deliberation entity"
                    }
                }
            }
        }
    }
};
