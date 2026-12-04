# This file is part of Open-Capture.
# Copyright Edissyum Consulting since 2020 under licence GPLv3

# Open-Capture is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

# Open-Capture is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.

# See LICENCE file at the root folder for more details.

# @dev : Nathan Cheval <nathan.cheval@edissyum.com>
# @dev: Serena tetart <serena.tetart@edissyum.com>

import os
import re
import subprocess
import tempfile
from flask import current_app

from src.backend.controllers import accounts


MAPPING = {
    'POSTAL_CODE': 'postal_code',
    'CITY': 'city',
    'NUM_STREET': 'num_address',
    'STREET': 'address',
    'ADD_ADDRESS': 'additional_address',
    'PHONE': 'phone',
    'EMAIL': 'email',
    'LASTNAME': 'lastname',
    'COMPANY': 'company',
    'FIRSTNAME': 'firstname'
}


def parse_output(output: str):
    final_dict = {}
    key = None
    # Keep the fine-tuned model's tags, including repeated phone numbers.
    for part in re.split(r"(<[^<>]*>)", output):
        if part.startswith('<') and part.endswith('>'):
            if part == '<SEP>':
                if key != 'PHONE':
                    key = None
                continue
            key = part[3:-1].upper() if part.startswith('<K_') else None
            if key not in MAPPING:
                key = None
            continue

        value = part.replace('\n', '').replace('[', '').replace(']', '').strip()
        if not key or not value:
            continue
        if key == 'PHONE' and key in final_dict:
            previous = final_dict[key]
            if not isinstance(previous, list):
                previous = [previous]
            if value not in previous:
                previous.append(value)
            final_dict[key] = previous
        else:
            final_dict[key] = value
    return final_dict


def normalize_contact(ai_contact):
    found_contact = {}
    for key, value in (ai_contact or {}).items():
        if key not in MAPPING or not value:
            continue
        if key == 'PHONE':
            # The legacy supplier table stores one phone number (VARCHAR(20)).
            numbers = value if isinstance(value, list) else [value]
            value = next((number.strip() for number in numbers
                          if isinstance(number, str) and 0 < len(number.strip()) <= 20
                          and any(char.isdigit() for char in number)), '')
        if not isinstance(value, str) or not value.strip():
            continue
        value = value.strip()[:254]
        if key in ('LASTNAME', 'COMPANY', 'CITY', 'STREET'):
            value = value.upper()
        elif key == 'FIRSTNAME':
            value = value.capitalize()
        elif key == 'EMAIL':
            value = value.lower()
        elif key == 'POSTAL_CODE' and len(value) != 5:
            value = ''
        # Match the SQL limits after case conversion as well.
        found_contact[MAPPING[key]] = value[:50 if key == 'CITY' else 254]
    return found_contact


def get_glibc_version():
    try:
        result = subprocess.run(
            ["ldd", "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return 0, 0
    out = (result.stdout + result.stderr).lower()
    m = re.search(r"glibc\s+(\d+)\.(\d+)", out) or re.search(r"(\d+)\.(\d+)", out)
    if m:
        return int(m.group(1)), int(m.group(2))
    return 0, 0


def has_cpu_flags():
    """
    Return True if the CPU has the flag AVX2 and FMA.
    """
    try:
        with open("/proc/cpuinfo", "r") as f:
            data = f.read().lower()
    except OSError:
        return False

    if "avx2" in data and "fma" in data:
        return True
    return False


def run_inference(img_path, log):
    model_path = current_app.config.get('CONTACT_MODEL')
    if not model_path or img_path is None:
        return {}

    # The legacy caller may still provide a PIL image instead of a file path.
    if not isinstance(img_path, (str, os.PathLike)):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = os.path.join(temp_dir, "contact.png")
            img_path.convert("RGB").save(image_path)
            return run_inference(image_path, log)

    img_path = os.path.abspath(img_path)
    if not os.path.isfile(img_path):
        log.info('Contact inference skipped: image file not found')
        return {}

    # A usable GGUF backend needs all three files in the same directory.
    required_files = {
        'llama-mtmd-cli',
        'Qwen3-VL-2B-Instruct-FT-Q4_K_M.gguf',
        'mmproj-Qwen3-VL-2B-Instruct-FT-f16.gguf'
    }
    workdir = None
    for root, _, files in os.walk(model_path):
        if required_files.issubset(files) and os.access(os.path.join(root, 'llama-mtmd-cli'), os.X_OK):
            workdir = os.path.abspath(root)
            break

    # Select the binary based on the glibc version and CPU flags
    if workdir is not None and has_cpu_flags() and get_glibc_version() >= (2, 39):
        num_threads = max(1, (os.cpu_count() or 1) - 1)

        cmd = [
            f"{workdir}/llama-mtmd-cli",
            "-m", f"{workdir}/Qwen3-VL-2B-Instruct-FT-Q4_K_M.gguf",
            "--mmproj", f"{workdir}/mmproj-Qwen3-VL-2B-Instruct-FT-f16.gguf",
            "--image", img_path,
            "--image-min-tokens", "256",
            "--image-max-tokens", "1024",
            "--threads", str(num_threads),
            "--temp", "0.0",
            "-p", "Extract sender's data in a python dictionary"
        ]

        try:
            result = subprocess.run(
                cmd,
                text=True,
                cwd=workdir,
                capture_output=True
            )
            if result.returncode == 0:
                return parse_output(result.stdout.replace("\n", "").replace('"', ''))
            log.info(f'GGUF contact inference failed (exit code {result.returncode}); using Transformers')
        except OSError as error:
            log.info(f'Unable to launch GGUF contact inference: {error}; using Transformers')

    # Qwen3 Transformers fallback, including Debian 12.
    try:
        import torch
        from transformers import Qwen3VLForConditionalGeneration, AutoProcessor

        # Keep the default dtype of the recent implementation without get_context_var.
        dtype = torch.bfloat16

        model = Qwen3VLForConditionalGeneration.from_pretrained(
            model_path,
            device_map="auto",
            dtype=dtype
        )
        model.eval()

        processor = AutoProcessor.from_pretrained(
            model_path,
            min_pixels=256 * 32 * 32,
            max_pixels=1024 * 32 * 32
        )
        messages = [{
            "role": "user",
            "content": [
                {"type": "image", "url": img_path},
                {"type": "text", "text": "Extract sender's data in a python dictionary"}
            ]
        }]
        inputs = processor.apply_chat_template(
            messages,
            tokenize=True,
            return_dict=True,
            return_tensors="pt",
            add_generation_prompt=True
        )
        inputs.pop("token_type_ids", None)
        inputs = {k: v.to(model.device) for k, v in inputs.items()}

        with torch.inference_mode():
            generated_ids = model.generate(
                **inputs,
                do_sample=False,
                max_new_tokens=256,
            )

            generated_ids_trimmed = [
                out_ids[len(in_ids):]
                for in_ids, out_ids in zip(inputs["input_ids"], generated_ids)
            ]
            generated_texts = processor.batch_decode(
                generated_ids_trimmed,
                skip_special_tokens=False,
                clean_up_tokenization_spaces=False
            )
            return parse_output(generated_texts[0]) if generated_texts else {}

    except Exception as error:
        log.error(f'Qwen3 contact inference failed: {error}')
        return {}


class FindContact:
    def __init__(self, log, image, database, customer_id):
        self.log = log
        self.nb_page = 1
        self.image = image
        self.database = database
        self.customer_id = customer_id

    def search_contact(self, data_name, data_value):
        where = f"LOWER({data_name}) LIKE LOWER(%s)"
        args = {
            'select': ['accounts_supplier.id as supplier_id', '*'],
            'table': ['accounts_supplier', 'addresses'],
            'left_join': ['accounts_supplier.address_id = addresses.id'],
            'where': [where],
            'data': [data_value]
        }
        existing_supplier = self.database.select(args)
        if existing_supplier:
            if self.customer_id:
                customer = self.database.select({
                    'select': ['siret', 'siren', 'vat_number'],
                    'table': ['accounts_customer'],
                    'where': ['id = %s'],
                    'data': [self.customer_id]
                })

                if customer:
                    for key in ('siret', 'siren', 'vat_number'):
                        supplier_value = existing_supplier[0].get(key)
                        customer_value = customer[0].get(key)
                        if supplier_value and customer_value and supplier_value == customer_value:
                            return {}
            return existing_supplier[0]
        return {}

    def run(self):
        if not current_app.config['CONTACT_MODEL']:
            self.log.info('No contact model configured, skipping contact search/creation')
            return None

        ai_contact = run_inference(self.image, self.log)
        found_contact = normalize_contact(ai_contact)

        if 'email' in found_contact:
            contact = self.search_contact('email', found_contact['email'])
            if contact:
                name = contact['name'] if contact['name'] else contact['lastname']
                self.log.info('Third-party account found with AI : ' + name + ' using email : ' + contact['email'])
                return [contact['vat_number'], {}, contact, '']

        if 'phone' in found_contact:
            contact = self.search_contact('phone', found_contact['phone'])
            if contact:
                name = contact['name'] if contact['name'] else contact['lastname']
                self.log.info('Third-party account found with AI : ' + name + ' using phone : ' + contact['phone'])
                return [contact['vat_number'], {}, contact, '']

        # Create contact if not exists
        if (('company' in found_contact and found_contact['company']) or
            ('lastname' in found_contact and found_contact['lastname'])):
            address = ''
            if ('address' in found_contact and found_contact['address'] and 'num_address' in found_contact
                and found_contact['num_address']):
                address = found_contact['num_address'] + ' ' + found_contact['address']
            elif 'address' in found_contact and found_contact['address']:
                address = found_contact['address']

            address_data = {
                'address1': address[:255],
                'address2': found_contact['additional_address'].title()[:255] if 'additional_address' in found_contact
                            else '',
                'city': found_contact['city'] if 'city' in found_contact else '',
                'postal_code': found_contact['postal_code'] if 'postal_code' in found_contact else ''
            }
            address, status = accounts.create_address(address_data)
            if status != 200 or not address.get('id'):
                self.log.error('Unable to create contact address')
                return None
            address_id = address['id']

            found_contact = {
                'bic': None,
                'duns': None,
                'siret': None,
                'siren': None,
                'country': None,
                'vat_number': None,
                'address_id': address_id,
                'informal_contact': True,
                'skip_auto_validate': False,
                'email': found_contact['email'] if 'email' in found_contact else '',
                'phone': found_contact['phone'] if 'phone' in found_contact else '',
                'name': found_contact['company'] if 'company' in found_contact else '',
                'lastname': found_contact['lastname'].upper() if 'lastname' in found_contact else '',
                'firstname': found_contact['firstname'].capitalize() if 'firstname' in found_contact else '',
            }
            found_contact = dict(list(found_contact.items()) + list(address_data.items()))
            contact, status = accounts.create_supplier(found_contact, True)
            if status == 200 and contact.get('id'):
                contact_name = found_contact['name'] if found_contact['name'] else found_contact['lastname']
                self.log.info(f'Third-party account created with AI : {contact_name}')
                found_contact['supplier_id'] = contact['id']
                return ['', {}, found_contact, '']
            self.log.error('Unable to create contact supplier')
        return None