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
import time
import shlex
import subprocess
import tempfile
from flask import current_app, g as current_context

from src.backend.controllers import accounts


def get_context_var(name, _index=None):
    """V3 equivalent of v4 helpers.get_context_var: values are stored in flask.g by create_classes_from_custom_id."""
    try:
        return getattr(current_context, name, None)
    except RuntimeError:
        return None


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

GGUF_BINARY = 'llama-mtmd-cli'
GGUF_MODEL = 'Qwen3-VL-2B-Instruct-FT-Q4_K_M.gguf'
GGUF_MMPROJ = 'mmproj-Qwen3-VL-2B-Instruct-FT-f16.gguf'
MAX_LOG_LENGTH = 3000


def _truncate(text, length=MAX_LOG_LENGTH, tail=False):
    text = '' if text is None else str(text)
    if len(text) <= length:
        return text
    if tail:
        return f'[...{len(text) - length} chars truncated...] ' + text[-length:]
    return text[:length] + f' [...{len(text) - length} chars truncated...]'


def parse_output(output: str, log):
    final_dict = {}
    ignored_tags = []
    key = None
    # Keep the fine-tuned model's tags, including repeated phone numbers.
    # Tags are case-insensitive: the model may emit <K_LASTNAME> or <k_lastname>, with or without <SEP>.
    for part in re.split(r"(<[^<>]*>)", output or ''):
        if part.startswith('<') and part.endswith('>'):
            tag = part.upper()
            if tag == '<SEP>':
                if key != 'PHONE':
                    key = None
                continue
            key = tag[3:-1].strip() if tag.startswith('<K_') else None
            if key not in MAPPING:
                if part not in ignored_tags:
                    ignored_tags.append(part)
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
    if ignored_tags:
        log.debug(f'[CONTACT_AI] parse_output: tags ignored (not in MAPPING) {ignored_tags}')
    return final_dict


def normalize_contact(ai_contact, log):
    found_contact = {}
    for key, value in (ai_contact or {}).items():
        if key not in MAPPING or not value:
            log.debug(f'[CONTACT_AI] normalize: key {key!r} ignored (unknown key or empty value)')
            continue
        if key == 'PHONE':
            # The legacy supplier table stores one phone number (VARCHAR(20)).
            numbers = value if isinstance(value, list) else [value]
            value = next((number.strip() for number in numbers
                          if isinstance(number, str) and 0 < len(number.strip()) <= 20
                          and any(char.isdigit() for char in number)), '')
            log.debug(f'[CONTACT_AI] normalize: phone candidates {numbers!r} -> kept {value!r}')
        if not isinstance(value, str) or not value.strip():
            log.debug(f'[CONTACT_AI] normalize: key {key!r} ignored (no usable value)')
            continue
        value = value.strip()[:254]
        if key in ('LASTNAME', 'COMPANY', 'CITY', 'STREET'):
            value = value.upper()
        elif key == 'FIRSTNAME':
            value = value.capitalize()
        elif key == 'EMAIL':
            value = value.lower()
        elif key == 'POSTAL_CODE' and len(value) != 5:
            log.debug(f'[CONTACT_AI] normalize: postal code {value!r} rejected (length != 5)')
            value = ''
        # Match the SQL limits after case conversion as well.
        found_contact[MAPPING[key]] = value[:50 if key == 'CITY' else 254]
    log.debug(f'[CONTACT_AI] normalize: result {found_contact!r}')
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
    log.debug(f'[CONTACT_AI] run_inference: CONTACT_MODEL={model_path!r}, image type={type(img_path).__name__}')
    if not model_path or img_path is None:
        log.debug('[CONTACT_AI] run_inference: skipped (no model configured or no image)')
        return {}

    # The legacy caller may still provide a PIL image instead of a file path.
    if not isinstance(img_path, (str, os.PathLike)):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = os.path.join(temp_dir, "contact.png")
            img_path.convert("RGB").save(image_path)
            log.debug(f'[CONTACT_AI] run_inference: PIL image saved to temporary file {image_path}')
            return run_inference(image_path, log)

    img_path = os.path.abspath(img_path)
    if not os.path.isfile(img_path):
        log.info('Contact inference skipped: image file not found')
        log.debug(f'[CONTACT_AI] run_inference: missing image {img_path}')
        return {}
    log.debug(f'[CONTACT_AI] run_inference: image {img_path} ({os.path.getsize(img_path)} bytes)')

    # The GGUF files are expected next to llama-mtmd-cli, at the root of the model folder.
    workdir = os.path.abspath(model_path)
    gguf_ok = os.path.isfile(os.path.join(workdir, GGUF_BINARY))
    cpu_ok = has_cpu_flags()
    glibc = get_glibc_version()
    log.debug(f'[CONTACT_AI] Backend selection: {GGUF_BINARY} present={gguf_ok}, AVX2+FMA={cpu_ok}, '
              f'glibc={glibc[0]}.{glibc[1]} (>= 2.39 required)')

    # Select the binary based on the glibc version and CPU flags
    if gguf_ok and cpu_ok and glibc >= (2, 39):
        num_threads = max(1, (os.cpu_count() or 1) - 1)

        cmd = [
            f"{workdir}/{GGUF_BINARY}",
            "-m", f"{workdir}/{GGUF_MODEL}",
            "--mmproj", f"{workdir}/{GGUF_MMPROJ}",
            "--image", img_path,
            "--image-min-tokens", "256",
            "--image-max-tokens", "1024",
            "--threads", str(num_threads),
            "--temp", "0.0",
            "-p", "Extract sender's data in a python dictionary"
        ]
        log.debug('[CONTACT_AI] GGUF: backend selected, command: ' + ' '.join(shlex.quote(part) for part in cmd))

        try:
            start = time.perf_counter()
            result = subprocess.run(
                cmd,
                text=True,
                cwd=workdir,
                capture_output=True
            )
            duration = time.perf_counter() - start
            log.debug(f'[CONTACT_AI] GGUF: finished in {duration:.2f}s, exit code {result.returncode}')
            if result.returncode == 0:
                log.debug('[CONTACT_AI] GGUF: raw output: ' + _truncate(result.stdout))
                parsed = parse_output(result.stdout.replace("\n", "").replace('"', ''), log)
                log.debug(f'[CONTACT_AI] GGUF: parsed output: {parsed!r}')
                if not parsed:
                    log.debug('[CONTACT_AI] GGUF: no <K_...> tag recognised in the output')
                return parsed
            log.info(f'GGUF contact inference failed (exit code {result.returncode}); using Transformers')
            log.debug('[CONTACT_AI] GGUF: stderr: ' + _truncate(result.stderr, tail=True))
        except OSError as error:
            log.info(f'Unable to launch GGUF contact inference: {error}; using Transformers')
    else:
        reasons = []
        if not gguf_ok:
            reasons.append(f'{GGUF_BINARY} not found in {workdir}')
        if not cpu_ok:
            reasons.append('CPU without AVX2/FMA')
        if glibc < (2, 39):
            reasons.append(f'glibc {glibc[0]}.{glibc[1]} < 2.39')
        log.debug('[CONTACT_AI] GGUF backend not used: ' + '; '.join(reasons) + ' -> Transformers backend')

    # Qwen3 Transformers fallback, including Debian 12.
    try:
        import torch
        import transformers
        from transformers import Qwen3VLForConditionalGeneration, AutoProcessor

        log.debug(f'[CONTACT_AI] Transformers: torch {torch.__version__}, transformers {transformers.__version__}, '
                  f'CUDA available={torch.cuda.is_available()}, threads={torch.get_num_threads()}')

        # dtype configurable via la configuration 'informalContactDtype' (bfloat16 par défaut)
        dtype_str = 'bfloat16'
        dtype_source = 'default'
        try:
            configurations = get_context_var('configurations', 10)
            if configurations and configurations.get('informalContactDtype'):
                dtype_str = configurations['informalContactDtype']
                dtype_source = 'configuration informalContactDtype'
        except Exception as error:
            log.info(f'Unable to read informalContactDtype configuration ({error}), using bfloat16')

        dtype_map = {
            "float32": torch.float32,
            "bfloat16": torch.bfloat16,
        }
        dtype = dtype_map.get(dtype_str)
        if dtype is None:
            log.error(f"Unsupported dtype: {dtype_str}")
            return {}
        log.debug(f'[CONTACT_AI] Transformers: dtype={dtype_str} ({dtype_source})')

        start = time.perf_counter()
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
        log.debug(f'[CONTACT_AI] Transformers: model and processor loaded in {time.perf_counter() - start:.2f}s '
                  f'on device {model.device}')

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
        log.debug(f'[CONTACT_AI] Transformers: {inputs["input_ids"].shape[-1]} input tokens')

        with torch.inference_mode():
            start = time.perf_counter()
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
            nb_tokens = len(generated_ids_trimmed[0]) if generated_ids_trimmed else 0
            log.debug(f'[CONTACT_AI] Transformers: generation finished in {time.perf_counter() - start:.2f}s, '
                      f'{nb_tokens} tokens generated' + (' (max_new_tokens limit reached)' if nb_tokens >= 256 else ''))

            raw = generated_texts[0] if generated_texts else ''
            log.debug('[CONTACT_AI] Transformers: raw output: ' + _truncate(raw))
            parsed = parse_output(raw, log) if raw else {}
            log.debug(f'[CONTACT_AI] Transformers: parsed output: {parsed!r}')
            if raw and not parsed:
                log.debug('[CONTACT_AI] Transformers: no <K_...> tag recognised in the output')
            return parsed

    except Exception as error:
        log.error(f'Qwen3 contact inference failed: {error}')
        log.debug(f'[CONTACT_AI] Transformers: exception {type(error).__name__}: {error!r}')
        return {}


class FindContact:
    def __init__(self, log, image, database, customer_id):
        self.log = log
        self.nb_page = 1
        self.image = image
        self.database = database
        self.customer_id = customer_id

    def search_contact(self, data_name, data_value):
        self.log.debug(f'[CONTACT_AI] search_contact: searching existing third party by {data_name} = {data_value!r}')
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
            self.log.debug(f'[CONTACT_AI] search_contact: {len(existing_supplier)} result(s), first supplier_id='
                           f'{existing_supplier[0].get("supplier_id")}')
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
                            self.log.debug(f'[CONTACT_AI] search_contact: result rejected, same {key} as customer '
                                           f'{self.customer_id} ({supplier_value!r})')
                            return {}
            return existing_supplier[0]
        self.log.debug(f'[CONTACT_AI] search_contact: no third party found by {data_name}')
        return {}

    def run(self):
        if not current_app.config['CONTACT_MODEL']:
            self.log.info('No contact model configured, skipping contact search/creation')
            return None

        self.log.debug(f'[CONTACT_AI] FindContact: start (image={self.image!r}, customer_id={self.customer_id!r})')
        start = time.perf_counter()
        ai_contact = run_inference(self.image, self.log)
        self.log.debug(f'[CONTACT_AI] FindContact: inference done in {time.perf_counter() - start:.2f}s')
        found_contact = normalize_contact(ai_contact, self.log)

        if not found_contact:
            self.log.debug('[CONTACT_AI] FindContact: no usable data returned by the AI')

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
            self.log.debug('[CONTACT_AI] FindContact: no existing third party, creating an informal contact')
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
            self.log.debug(f'[CONTACT_AI] FindContact: address to create {address_data!r}')
            address, status = accounts.create_address(address_data)
            self.log.debug(f'[CONTACT_AI] FindContact: create_address -> status {status}, response {address!r}')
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
            self.log.debug(f'[CONTACT_AI] FindContact: third party to create {found_contact!r}')
            contact, status = accounts.create_supplier(found_contact, True)
            self.log.debug(f'[CONTACT_AI] FindContact: create_supplier -> status {status}, response {contact!r}')
            if status == 200 and contact.get('id'):
                contact_name = found_contact['name'] if found_contact['name'] else found_contact['lastname']
                self.log.info(f'Third-party account created with AI : {contact_name}')
                found_contact['supplier_id'] = contact['id']
                return ['', {}, found_contact, '']
            self.log.error('Unable to create contact supplier')
        elif found_contact:
            self.log.debug('[CONTACT_AI] FindContact: neither company nor lastname found, no contact created')
        return None
