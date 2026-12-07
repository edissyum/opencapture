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

# @dev : Nathan Cheval <nathan.cheval@outlook.fr>

import os
import uuid
import json
import hashlib
from datetime import datetime
from flask import current_app
from src.backend import verifier_exports
from src.backend.classes.Files import Files
from src.backend.classes.PyTesseract import PyTesseract
from src.backend.scripting_functions import send_to_workflow, launch_script_verifier
from src.backend.functions import delete_documents, rotate_document, find_workflow_with_ia
from src.backend.controllers import verifier, accounts, attachments, artificial_intelligence
from src.backend.process import (find_date, find_due_date, find_footer, find_invoice_number, find_supplier,
                                 find_custom, find_delivery_number, find_footer_raw, find_quotation_number,
                                 find_currency, find_contact, find_subject, find_with_ai, find_name)


class DictX(dict):
    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError as k:
            raise AttributeError(k)

    def __setattr__(self, key, value):
        self[key] = value

    def __delattr__(self, key):
        try:
            del self[key]
        except KeyError as k:
            raise AttributeError(k)

    def __repr__(self):
        return '<DictX ' + dict.__repr__(self) + '>'


def execute_outputs(output_info, log, regex, document_data, database):
    path = None
    data = output_info['data']
    ocrise = output_info['ocrise']
    compress_type = output_info['compress_type']

    if output_info['output_type_id'] == 'export_xml':
        path, _ = verifier_exports.export_xml(data, log, document_data, database)
    elif output_info['output_type_id'] == 'export_mem':
        verifier_exports.export_mem(output_info['data'], document_data, log, regex, database)
    elif output_info['output_type_id'] == 'export_coog':
        verifier_exports.export_coog(output_info['data'], document_data, log, database)
    elif output_info['output_type_id'] == 'export_pdf':
        path, _ = verifier_exports.export_pdf(data, log, document_data, compress_type, ocrise)
    elif output_info['output_type_id'] == 'export_facturx':
        path, _ = verifier_exports.export_facturx(data, log, regex, document_data)
    elif output_info['output_type_id'] == 'export_opencrm':
        path, _ = verifier_exports.export_opencrm(data, document_data, log, database)

    output_info['file_path'] = path
    return output_info


def insert(args, files, database, datas, full_jpg_filename, file, original_file, supplier, status, nb_pages, docservers,
           workflow_settings, log, allow_auto):
    try:
        filename = os.path.splitext(files.custom_file_name)
        improved_img = filename[0] + '_improved' + filename[1]
        os.remove(files.custom_file_name)
        os.remove(improved_img)
    except FileNotFoundError:
        pass

    now = datetime.now()
    year_and_month = now.strftime('%Y') + '/' + now.strftime('%m')
    path = docservers['VERIFIER_IMAGE_FULL'] + '/' + year_and_month + '/' + full_jpg_filename + '-001.jpg'

    with open(file, 'rb') as _f:
        md5 = hashlib.md5( _f.read()).hexdigest()

    document_data = {
        'filename': os.path.basename(file),
        'md5': md5,
        'path': os.path.dirname(file),
        'img_width': str(files.get_width(path)),
        'full_jpg_filename': full_jpg_filename + '-001.jpg',
        'original_filename': original_file,
        'positions': json.dumps(datas['positions']),
        'datas': json.dumps(datas['datas']),
        'pages': json.dumps(datas['pages']),
        'form_id': datas['form_id'],
        'nb_pages': nb_pages,
        'status': status,
        'customer_id': 0
    }

    if supplier:
        document_data.update({
            'supplier_id': supplier[2]['supplier_id']
        })
    else:
        if workflow_settings and ('allow_third_party_validation' in workflow_settings['process'] and
                                  workflow_settings['process']['allow_third_party_validation']):
            document_data['status'] = 'WAIT_THIRD_PARTY'

    if 'customer_id' in args and args['customer_id']:
        document_data.update({
            'customer_id': args['customer_id']
        })
    else:
        if 'workflow_id' in args and args['workflow_id'] and workflow_settings:
            if 'customer_id' in workflow_settings['input'] and workflow_settings['input']['customer_id']:
                document_data.update({
                    'customer_id': workflow_settings['input']['customer_id']
                })

    insert_document = True

    if workflow_settings:
        document_data['workflow_id'] = workflow_settings['id']
        if workflow_settings['input']['apply_process'] and allow_auto:
            if workflow_settings['process']['delete_documents']:
                insert_document = False
                delete_documents(docservers, document_data['path'], document_data['filename'], full_jpg_filename)
        elif 'api_only' in workflow_settings['process'] and workflow_settings['process']['api_only']:
            insert_document = True
            datas['datas']['api_only'] = True
            delete_documents(docservers, document_data['path'], document_data['filename'], full_jpg_filename)

    if insert_document:
        document_data['datas'] = json.dumps(datas['datas'])
        document_id = database.insert({
            'table': 'documents',
            'columns': document_data
        })

        if 'attachments' in args and args['attachments']:
            from_api = False
            if 'isMail' in args and args['isMail']:
                from_api = True
            attachments.handle_uploaded_file(args['attachments'], document_id, None, 'verifier', from_api)

        if 'splitter_batch_id' in args and args['splitter_batch_id']:
            splitter_attachments = attachments.get_attachments_by_batch_id(args['splitter_batch_id'], False)
            if splitter_attachments[0]:
                for attachment in splitter_attachments[0]:
                    database.update({
                        'table': ['attachments'],
                        'set': {
                            'document_id': document_id
                        },
                        'where': ['id = %s'],
                        'data': [attachment['id']]
                    })
        return document_id

    log.info('Document not inserted in database based on workflow settings')
    return None


def convert(file, files, ocr, nb_pages, tesseract_function, convert_function, custom_pages=False):
    if custom_pages:
        try:
            filename = os.path.splitext(files.custom_file_name)
            improved_img = filename[0] + '_improved' + filename[1]
            os.remove(files.custom_file_name)
            os.remove(improved_img)
        except FileNotFoundError:
            pass
        files.pdf_to_jpg(file, nb_pages, open_img=False, is_custom=True, convert_function=convert_function)
    else:
        files.pdf_to_jpg(file, 1, convert_function=convert_function)
        ocr.text = return_text(files.img, tesseract_function, ocr)
        files.pdf_to_jpg(files.jpg_name, 1, True, True, 'header', convert_function=convert_function)
        ocr.header_text = return_text(files.img, tesseract_function, ocr)
        files.pdf_to_jpg(files.jpg_name, 1, True, True, 'footer', convert_function=convert_function)
        ocr.footer_text = return_text(files.img, tesseract_function, ocr)
        if nb_pages > 1:
            files.pdf_to_jpg(file, nb_pages, last_image=True, convert_function=convert_function)
            ocr.last_text = return_text(files.img, tesseract_function, ocr)
            files.pdf_to_jpg(files.jpg_name_last, nb_pages, True, True, 'header', True, convert_function=convert_function)
            ocr.header_last_text = return_text(files.img, tesseract_function, ocr)
            files.pdf_to_jpg(files.jpg_name_last, nb_pages, True, True, 'footer', True, convert_function=convert_function)
            ocr.footer_last_text = return_text(files.img, tesseract_function, ocr)


def return_text(img, tesseract_function, ocr):
    if tesseract_function == 'text_builder':
        lines = []
        for line in ocr.text_builder(img).split('\n'):
            lines.append(DictX({'content': line, 'position': []}))
        return lines
    else:
        return ocr.line_box_builder(img)


def found_data_recursively(log, data_name, ocr, file, nb_pages, text_by_pages, data_class, _res, files, configurations,
                           tesseract_function, convert_function):
    if data_name == 'contact':
        data_class.image = files.jpg_name

    data = data_class.run()
    if not data:
        improved_image = files.img_name + '_improved.jpg'
        improved_header_image = files.img_name + '_header_improved.jpg'
        improved_footer_image = files.img_name + '_footer_improved.jpg'

        if not os.path.isfile(improved_image):
            improved_image = files.improve_image_detection(files.jpg_name, remove_lines=True)
        if not os.path.isfile(improved_header_image):
            improved_header_image = files.improve_image_detection(files.jpg_name_header, remove_lines=False)
        if not os.path.isfile(improved_footer_image):
            improved_footer_image = files.improve_image_detection(files.jpg_name_footer, remove_lines=False)

        image = files.open_image_return(improved_image)
        if data_name == 'contact':
            data_class.image = improved_image

        data_class.text = return_text(image, tesseract_function, ocr)

        image = files.open_image_return(improved_header_image)
        data_class.header_text = return_text(image, tesseract_function, ocr)

        image = files.open_image_return(improved_footer_image)
        data_class.footer_text = return_text(image, tesseract_function, ocr)

        if data_name == 'firstname_lastname':
            data_class.improved = True

        data = data_class.run()
        if not data:
            data_class.text = ocr.last_text
            data_class.header_text = ocr.header_last_text
            data_class.footer_text = ocr.footer_last_text
            data_class.nb_page = nb_pages
            data_class.custom_page = True
            data = data_class.run()
        if data:
            data.append(nb_pages)

    i = 0
    tmp_nb_pages = nb_pages
    order = 'desc'
    if 'verifierOrderSearch' in configurations and configurations['verifierOrderSearch'] == 'asc':
        order = 'asc'
        tmp_nb_pages = 0

    while not data:
        if order == 'asc':
            tmp_nb_pages = tmp_nb_pages + 1
        else:
            tmp_nb_pages = tmp_nb_pages - 1

        if 'verifierMaxPageSearch' in configurations and int(configurations['verifierMaxPageSearch']) > 0:
            if order == 'asc':
                if i == int(configurations['verifierMaxPageSearch']) or int(tmp_nb_pages) + 1 == nb_pages or nb_pages == 1:
                    break
            else:
                if i == int(configurations['verifierMaxPageSearch']) or int(tmp_nb_pages) - 1 == 0 or nb_pages == 1:
                    break
        else:
            if order == 'asc':
                if int(tmp_nb_pages) + 1 == nb_pages or nb_pages == 1:
                    break
            else:
                if int(tmp_nb_pages) - 1 == 0 or nb_pages == 1:
                    break

        log.debug('Search ' + data_name + ' in page ' + str(tmp_nb_pages))
        log.debug('Convert document to images and extract text using OCR for page ' + str(tmp_nb_pages))
        convert(file, files, ocr, tmp_nb_pages, tesseract_function, convert_function, True)
        _file = files.custom_file_name
        image = files.open_image_return(_file)

        if tmp_nb_pages not in text_by_pages:
            text_by_pages[tmp_nb_pages] = return_text(image, tesseract_function, ocr)

        data_class.text = text_by_pages[tmp_nb_pages]
        files.pdf_to_jpg(file, tmp_nb_pages, True, True, 'header', convert_function=convert_function)
        data_class.header_text = return_text(files.img, tesseract_function, ocr)

        files.pdf_to_jpg(file, tmp_nb_pages, True, True, 'footer', convert_function=convert_function)
        data_class.footer_text = return_text(files.img, tesseract_function, ocr)

        data_class.nb_page = tmp_nb_pages
        data_class.custom_page = True

        data = data_class.run()

        i += 1

    if data and data[0]:
        if data_name == 'firstname_lastname':
            if data[0]:
                if 'firstname' in data[0] and 'lastname' in data[0]:
                    _res['datas'].update({'firstname': data[0]['firstname']})
                    _res['datas'].update({'lastname': data[0]['lastname']})
                elif 'firstname' in data[0]:
                    _res['datas'].update({'firstname': data[0]['firstname']})
                elif 'lastname' in data[0]:
                    _res['datas'].update({'lastname': data[0]['lastname']})
            if data[1]:
                if 'firstname' in data[1] and 'lastname' in data[1]:
                    _res['positions'].update({'firstname': data[1]['firstname']})
                    _res['positions'].update({'lastname': data[1]['lastname']})
                elif 'firstname' in data[0]:
                    _res['positions'].update({'firstname': data[1]['firstname']})
                elif 'lastname' in data[0]:
                    _res['positions'].update({'lastname': data[1]['lastname']})
            if data[2]:
                if 'firstname' in data[0] and 'lastname' in data[0]:
                    _res['pages'].update({'firstname': data[2]})
                    _res['pages'].update({'lastname': data[2]})
                elif 'firstname' in data[0]:
                    _res['pages'].update({'firstname': data[2]})
                elif 'lastname' in data[0]:
                    _res['pages'].update({'lastname': data[2]})
        else:
            _res['datas'].update({data_name: data[0]})
            if data[1]:
                _res['positions'].update({data_name: files.reformat_positions(data[1])})
            if data[2]:
                _res['pages'].update({data_name: data[2]})
    return _res


def process(args, file, log, config, files, ocr, regex, database, docservers, configurations, languages):
    filename = os.path.basename(file)
    log.info('Processing file using workflow&nbsp;<strong>' + args['workflow_id'] + '</strong>&nbsp;: ' + filename)
    datas = {
        'datas': {},
        'pages': {},
        'positions': {}
    }

    if args.get('msg'):
        if args['msg'].get('custom_fields'):
            for cf in args['msg']['custom_fields']:
                datas['datas'].update({f'custom_{cf}': args['msg']['custom_fields'][cf]})

    nb_pages = 1
    original_file = os.path.basename(file)
    if file.lower().endswith('.pdf'):
        nb_pages = files.get_pages(docservers, file)
        splitted_file = os.path.basename(file).split('_')
        if splitted_file[0] == 'SPLITTER':
            original_file = os.path.basename(file).split('_')
            original_file = original_file[1] + '_' + original_file[2] + '.pdf'

    log.debug('Number of pages in document : ' + str(nb_pages))

    workflow_settings = None
    if 'workflow_id' in args:
        workflow_settings = database.select({
            'select': ['*'],
            'table': ['workflows'],
            'where': ['workflow_id = %s', 'module = %s'],
            'data': [args['workflow_id'], 'verifier']
        })
        if workflow_settings:
            workflow_settings = workflow_settings[0]
            if workflow_settings['input']['rotation'] and workflow_settings['input']['rotation'] != 'no_rotation':
                rotate_document(file, workflow_settings['input']['rotation'])
                log.info('Document rotated by ' + str(workflow_settings['input']['rotation']) +
                         '° based on workflow settings')
        else:
            log.error('Workflow not found in database : ' + args['workflow_id'])
            return None

    system_fields_to_find = []
    custom_fields_to_find = []

    convert_function = 'pdf2image'
    tesseract_function = 'line_box_builder'

    if workflow_settings:
        if 'tesseract_function' in workflow_settings['process'] and workflow_settings['process']['tesseract_function']:
            tesseract_function = workflow_settings['process']['tesseract_function']
        if 'convert_function' in workflow_settings['process'] and workflow_settings['process']['convert_function']:
            convert_function = workflow_settings['process']['convert_function']

        if workflow_settings['input']['apply_process']:
            for field in workflow_settings['process']['system_fields']:
                system_fields_to_find.append(field)
            if 'custom_fields' in workflow_settings['process'] and workflow_settings['process']['custom_fields']:
                for field in workflow_settings['process']['custom_fields']:
                    custom_fields_to_find.append(field)
        else:
            custom_fields_to_find = []

        if 'ai_model_id' in workflow_settings['input'] and workflow_settings['input']['ai_model_id']:
            ai_model_id = workflow_settings['input']['ai_model_id']
            res = find_workflow_with_ia(file, ai_model_id, database, docservers, Files, ocr, log, 'verifier')
            if res:
                log.info('Workflow with AI model ' + str(ai_model_id) + ' found for document, send to workflow : ' + res)
                return send_to_workflow({
                    'log': log,
                    'file': file,
                    'ip': args['ip'],
                    'workflow_id': res,
                    'datas': args['datas'],
                    'user_info': args['user_info'],
                    'custom_id': args['custom_id']
                })

    log.debug('Convert function to use for document processing : ' + convert_function)
    log.debug('Tesseract function to use for document processing : ' + tesseract_function)
    log.debug('System fields to find in document based on workflow settings : ' + ', '.join(system_fields_to_find))
    log.debug('Custom fields to find in document based on workflow settings : ' + ', '.join(map(str, custom_fields_to_find)))

    supplier = None
    supplier_lang_different = False

    if 'supplier' in args and args['supplier']:
        log.debug('Supplier informations provided in upload, try to find supplier in database using given informations')
        if 'column' in args['supplier'] and args['supplier']['column']:
            if 'value' in args['supplier'] and args['supplier']['value']:
                column = args['supplier']['column']
                value = args['supplier']['value']

                supplier_found = database.select({
                    'select': ['accounts_supplier.id as supplier_id', '*'],
                    'table': ['accounts_supplier', 'addresses'],
                    'left_join': ['accounts_supplier.address_id = addresses.id'],
                    'where': [column + ' = %s', 'accounts_supplier.status <> %s'],
                    'data': [value, 'DEL']
                })

                if supplier_found:
                    supplier = [supplier_found[0]['vat_number'], (('', ''), ('', '')), supplier_found[0], False,
                                column]
                    log.info('Supplier found using given informations in upload : ' + supplier[2]['name'] +
                             ' using ' + column.upper() + ' : ' + value)
                else:
                    if column in ['siret', 'siren', 'vat_number']:
                        token_insee, _ = verifier.get_token_insee()
                        if token_insee or column == 'vat_number':
                            status = 400
                            address_args = {}
                            supplier_args = {}
                            if column == 'vat_number':
                                res, status = verifier.verify_vat_number(value, full=True)
                                if status == 200:
                                    address = res['address'].split('\n')
                                    postal_code = address[1].split(' ')[0]
                                    city = address[1].split(' ')[1]
                                    address_args = {
                                        'address1': address[0],
                                        'postal_code': postal_code,
                                        'city': city
                                    }
                                    supplier_args = {
                                        'name': res['name'],
                                        'siren': value[4:13],
                                        'siret': '',
                                        'vat_number': value
                                    }
                            if column == 'siren':
                                res, status = verifier.verify_siren(token_insee, value, full=True)
                                if status == 200:
                                    if res['uniteLegale'] and len(res['uniteLegale']['periodesUniteLegale']) >= 1:
                                        vat_number_key = (12 + (3 * (int(value) % 97)) % 97) % 97
                                        supplier_args = {
                                            'name': res['uniteLegale']['periodesUniteLegale'][0]['denominationUniteLegale'],
                                            'siret': '',
                                            'siren': value,
                                            'vat_number': 'FR' + str(vat_number_key) + value
                                        }
                            if column == 'siret':
                                res, status = verifier.verify_siret(token_insee, value, full=True)
                                if status == 200:
                                    insee = res['etablissement']
                                    address_args = {
                                        'address1': str(insee['adresseEtablissement']['numeroVoieEtablissement']) + ' ' +
                                                    str(insee['adresseEtablissement']['typeVoieEtablissement']) + ' ' +
                                                    str(insee['adresseEtablissement']['libelleVoieEtablissement']),
                                        'postal_code': insee['adresseEtablissement']['codePostalEtablissement'],
                                        'city': insee['adresseEtablissement']['libelleCommuneEtablissement']
                                    }
                                    vat_number_key = (12 + (3 * (int(insee['siren']) % 97)) % 97) % 97
                                    supplier_args = {
                                        'name': insee['uniteLegale']['denominationUniteLegale'],
                                        'siret': insee['siret'],
                                        'siren': insee['siren'],
                                        'vat_number': 'FR' + str(vat_number_key) + insee['siren']
                                    }

                            if status == 200:
                                if address_args:
                                    address_id, status = accounts.create_address(address_args)
                                    supplier_args['address_id'] = address_id['id']

                                res, status = accounts.create_supplier(supplier_args)
                                if status == 200:
                                    data = {
                                        'supplier_id': res['id'],
                                        'vat_number': supplier_args['vat_number'],
                                        'siren': supplier_args['siren'],
                                        'siret': supplier_args['siret'],
                                        'duns': '',
                                        'bic': '',
                                        'name': supplier_args['name'],
                                        'city': address_args['city'] if address_args else None,
                                        'country': '',
                                        'postal_code': address_args['postal_code'] if address_args else None,
                                        'address1': address_args['address1'] if address_args else None,
                                        'address2': '',
                                        'get_only_raw_footer': False,
                                        'skip_auto_validate': False,
                                        'document_lang': ''
                                    }
                                    supplier = [data['vat_number'], (('', ''), ('', '')), data, False, column]
                                    log.info('Supplier created using INSEE database : ' + supplier[2]['name']
                                             + ' with ' + column.upper() + ' : ' + value)

    customer_id = None
    if not supplier or not supplier[0] or not supplier[2]:
        if 'customer_id' in workflow_settings['input'] and workflow_settings['input']['customer_id']:
            customer_id = workflow_settings['input']['customer_id']

    log.debug('Customer id associated to document based on workflow settings : ' + str(customer_id))

    log.debug('Convert document to images and extract text using OCR for the first time')
    convert(file, files, ocr, nb_pages, tesseract_function, convert_function)
    log.debug('Converted document to images and extracted text using OCR for the first time successfully')

    if 'contact' in system_fields_to_find or 'firstname_lastname' in system_fields_to_find:
        log.debug('[CONTACT_AI] CONTACT_MODEL = ' + str(current_app.config['CONTACT_MODEL']) +
                  ' (expected folder : ' + os.path.join(current_app.instance_path,
                                                        'artificial_intelligence/contact/') + ')')
    if 'contact' in system_fields_to_find:
        if not workflow_settings['input']['apply_process']:
            log.debug('[CONTACT_AI] Field "contact" ignored : apply_process is disabled in the workflow')
        elif 'name' in system_fields_to_find:
            log.debug('[CONTACT_AI] Field "contact" ignored : field "name" is also selected and takes precedence')
        elif supplier and supplier[0] and supplier[2]:
            log.debug('[CONTACT_AI] Field "contact" ignored : supplier already provided (upload / REST)')

    if workflow_settings['input']['apply_process']:
        log.debug('Start to find supplier or contact in document based on workflow settings')
        if 'name' in system_fields_to_find or 'contact' in system_fields_to_find :
            # Find supplier in document if not send using upload rest
            if not supplier or not supplier[0] or not supplier[2]:
                if 'name' in system_fields_to_find:
                    log.debug('Search supplier')
                    supplier = find_supplier.FindSupplier(ocr, log, regex, database, files, nb_pages, 1,
                                                          False, customer_id).run()

                    i = 0
                    tmp_nb_pages = nb_pages
                    while not supplier:
                        tmp_nb_pages = tmp_nb_pages - 1
                        if 'verifierMaxPageSearch' in configurations and int(configurations['verifierMaxPageSearch']) > 0:
                            if i == int(configurations['verifierMaxPageSearch']) or int(tmp_nb_pages) - 1 == 0 or nb_pages == 1:
                                break
                        else:
                            if int(tmp_nb_pages) - 1 == 0 or nb_pages == 1:
                                break

                        log.debug('Search supplier in page ' + str(tmp_nb_pages))
                        log.debug('Convert document to images and extract text using OCR for page ' + str(tmp_nb_pages))
                        convert(file, files, ocr, tmp_nb_pages, tesseract_function, convert_function, True)
                        supplier = find_supplier.FindSupplier(ocr, log, regex, database, files, nb_pages, tmp_nb_pages,
                                                              True, customer_id).run()
                        i += 1
                elif 'contact' in system_fields_to_find:
                    log.debug('Find informal contact using AI model')
                    if current_app.config['CONTACT_MODEL']:
                        supplier = find_contact.FindContact(log, files.jpg_name, database, customer_id).run()
                    else:
                        log.info('The AI to detect contact is not available, skip it')

            if supplier and supplier[2]:
                datas['datas'].update({
                    'name': supplier[2]['name'],
                    'vat_number': supplier[2]['vat_number'],
                    'siret': supplier[2]['siret'],
                    'siren': supplier[2]['siren'],
                    'duns': supplier[2]['duns'],
                    'bic': supplier[2]['bic'],
                    'email': supplier[2]['email'],
                    'firstname': supplier[2]['firstname'],
                    'lastname': supplier[2]['lastname'],
                    'phone': supplier[2]['phone'],
                    'address1': supplier[2]['address1'],
                    'address2': supplier[2]['address2'],
                    'postal_code': supplier[2]['postal_code'],
                    'city': supplier[2]['city'],
                    'country': supplier[2]['country']
                })

                if 'civility' in supplier[2] and supplier[2]['civility']:
                    if not str(supplier[2]['civility']).isnumeric():
                        supplier[2]['civility'] = 1 if supplier[2]['civility'].lower() in ['male'] else 2

                    datas['datas'].update({
                        'civility': int(supplier[2]['civility'])
                    })

                if supplier[1]:
                    datas['positions'].update({
                        supplier[4]: files.reformat_positions(supplier[1])
                    })
                if supplier[3]:
                    datas['pages'].update({
                        supplier[4]: supplier[3]
                    })

                if 'document_lang' in supplier[2] and supplier[2]['document_lang'] and \
                        configurations['locale'] != supplier[2]['document_lang']:
                    supplier_lang_different = True
                    regex = {}
                    _regex = database.select({
                        'select': ['regex_id', 'content'],
                        'table': ['regex'],
                        'where': ["lang IN ('global', %s)"],
                        'data': [supplier[2]['document_lang']]
                    })

                    for _r in _regex:
                        regex[_r['regex_id']] = _r['content']
                    ocr = PyTesseract(supplier[2]['document_lang'], log, config, docservers)
                    convert(file, files, ocr, nb_pages, tesseract_function, convert_function)

    ai_llm = None
    if workflow_settings:
        if 'ai_llm' in workflow_settings['process'] and workflow_settings['process']['ai_llm']:
            if workflow_settings['process']['ai_llm'] != 'no_ai_llm':
                ai_llm = workflow_settings['process']['ai_llm']

        log.debug('AI LLM model to use for document processing based on workflow settings : ' + str(ai_llm))

        if supplier and 'form_id' in supplier[2] and supplier[2]['form_id']:
            form_exists = database.select({
                'select': ['id'],
                'table': ['form_models'],
                'where': ['id = %s', 'status <> %s'],
                'data': [supplier[2]['form_id'], 'DEL']
            })
            if not form_exists:
                log.debug('Form model associated to supplier not found in database, ignore it')
                supplier[2]['form_id'] = None

        if 'override_supplier_form' in workflow_settings['process'] and \
                workflow_settings['process']['override_supplier_form'] or \
                not supplier or ('form_id' not in supplier[2] or not supplier[2]['form_id']):
            datas.update({'form_id': workflow_settings['process']['form_id']})
        elif ('override_supplier_form' not in workflow_settings['process'] or
              not workflow_settings['process']['override_supplier_form']) and supplier and supplier[2]['form_id']:
            log.info('Use supplier form based on supplier settings : ' + str(supplier[2]['form_id']))
            datas.update({'form_id': supplier[2]['form_id']})

    if 'form_id' not in datas or not datas['form_id']:
        datas.update({'form_id': 0})

    text_by_pages = [None] * nb_pages

    if custom_fields_to_find:
        log.debug('Start to find custom fields in document based on workflow settings')
        # Find custom informations using mask
        custom_fields = find_custom.FindCustom(log, regex, config, ocr, files, supplier, file, database, docservers,
                                               datas['form_id'], custom_fields_to_find,False,
                                               configurations, languages).run_using_positions_mask()
        if custom_fields:
            for field in custom_fields:
                datas['datas'].update({field: custom_fields[field][0]})
                if custom_fields[field][1]:
                    datas['positions'].update({field: files.reformat_positions(custom_fields[field][1])})
                if custom_fields[field][2]:
                    datas['pages'].update({field: custom_fields[field][2]})

        ids_array = []
        for field in custom_fields_to_find:
            ids_array.append(field)

        # Find custom informations using regex
        custom_fields_regex = database.select({
            'select': ['id', 'label', "settings #>> '{regex}'as regex_settings"],
            'table': ['custom_fields'],
            'where': ['status <> %s', 'module = %s', "settings #>> '{regex}' is not null", "enabled = %s",
                      "id IN (" + ','.join(map(str, custom_fields_to_find)) + ")"],
            'data': ['DEL', 'verifier', True]
        })

        for custom_field in custom_fields_regex:
            custom_field_class = find_custom.FindCustom(log, regex, config, ocr, files, supplier, file, database,
                                                        docservers, datas['form_id'], custom_fields_to_find,
                                                        custom_field, configurations, languages)
            custom_field = 'custom_' + str(custom_field['id'])
            datas = found_data_recursively(log, custom_field, ocr, file, nb_pages, text_by_pages, custom_field_class,
                                           datas, files, configurations, tesseract_function, convert_function)

    footer = None
    if ai_llm:
        llm_model, _ = artificial_intelligence.get_model_llm_by_id(ai_llm)
        if 'errors' in llm_model:
            log.info('AI LLM model not found for identifier : ' + str(ai_llm))
            log.info('Use of AI LLM is disabled, fallback to standard processing')
            ai_llm = False
        else:
            log.info(f"Use of the following AI LLM to find document details : {llm_model['name']} ({llm_model['provider']})")

            ai_chat = find_with_ai.FindWithAI(log, ocr, llm_model)
            ai_invoice_values = ai_chat.find_invoice_info(file)
            if ai_invoice_values:
                if 'supplier' in ai_invoice_values and ai_invoice_values['supplier']:
                    log.info('Supplier found using AI : ' + str(ai_invoice_values['supplier']['name']))
                    datas['datas']['name'] = ai_invoice_values['supplier']['name']
                    for key in ai_invoice_values['supplier']:
                        if ai_invoice_values['supplier'][key] and 'name' not in key:
                            log.info(f"{key} found using AI : {str(ai_invoice_values['supplier'][key])}")
                            datas['datas'][key] = ai_invoice_values['supplier'][key]

                    if 'vat_number' in ai_invoice_values['supplier'] and ai_invoice_values['supplier']['vat_number']:
                        vat_number = ai_invoice_values['supplier']['vat_number']
                        supplier_found = database.select({
                            'select': ['accounts_supplier.id as supplier_id', '*'],
                            'table': ['accounts_supplier'],
                            'where': ['vat_number = %s', 'accounts_supplier.status <> %s'],
                            'data': [vat_number, 'DEL']
                        })

                        if supplier_found:
                            log.info('Supplier matched in database using VAT NUMBER : ' + supplier_found[0]['name'])
                            supplier = [supplier_found[0]['vat_number'], (('', ''), ('', '')), supplier_found[0], False,
                                        'vat_number']

                if 'line_items' in ai_invoice_values and ai_invoice_values['line_items']:
                    cpt_lines = 0
                    for line in ai_invoice_values['line_items']:
                        index_poste = 'poste' if cpt_lines == 0 else 'poste_' + str(cpt_lines)
                        index_unite = 'unite' if cpt_lines == 0 else 'unite_' + str(cpt_lines)
                        index_ht = 'line_ht' if cpt_lines == 0 else 'line_ht_' + str(cpt_lines)
                        index_quantity = 'quantity' if cpt_lines == 0 else 'quantity_' + str(cpt_lines)
                        index_unit = 'unit_price' if cpt_lines == 0 else 'unit_price_' + str(cpt_lines)
                        index_reference = 'reference' if cpt_lines == 0 else 'reference_' + str(cpt_lines)
                        index_description = 'description' if cpt_lines == 0 else 'description_' + str(cpt_lines)

                        datas['datas'][index_poste] = line['poste'] if 'poste' in line else ''
                        datas['datas'][index_unite] = line['unite'] if 'unite' in line else ''
                        datas['datas'][index_ht] = line['total_price'] if 'total_price' in line else ''
                        datas['datas'][index_unit] = line['unit_price'] if 'unit_price' in line else ''
                        datas['datas'][index_quantity] = line['quantity'] if 'quantity' in line else ''
                        datas['datas'][index_reference] = line['reference'] if 'reference' in line else ''
                        datas['datas'][index_description] = line['description'] if 'description' in line else ''
                        cpt_lines += 1

                for value in ai_invoice_values:
                    if ai_invoice_values[value] and value not in datas['datas']:
                        if isinstance(ai_invoice_values[value], (str, int, float)):
                            if int(configurations['timeDelta']) not in [-1, 0]:
                                if value in ['document_date', 'document_due_date']:
                                    today = datetime.now()
                                    doc_date = datetime.strptime(ai_invoice_values[value], '%Y-%m-%d')
                                    timedelta = today - doc_date

                                    if timedelta.days > int(configurations['timeDelta']):
                                        log.info(f"{value} is older than {configurations['timeDelta']} days : {str(ai_invoice_values[value])}")
                                        continue
                                    if timedelta.days < 0:
                                        log.info(f"{value} is in the future : {str(ai_invoice_values[value])}")
                                        continue

                            log.info(f"{value} found using AI : {str(ai_invoice_values[value])}")
                            datas['datas'][value] = ai_invoice_values[value]
            else:
                log.info('No data found using AI LLM, fallback to standard processing')
                ai_llm = False

    if 'firstname_lastname' in system_fields_to_find and ai_llm:
        log.debug('[CONTACT_AI] Field "firstname_lastname" ignored : data already found by the AI LLM')
    if workflow_settings['input']['apply_process'] and not ai_llm:
        log.debug('Start to find system fields in document based on workflow settings')
        if 'invoice_number' in system_fields_to_find:
            log.debug('Search for invoice number in document')
            invoice_number_class = find_invoice_number.FindInvoiceNumber(ocr, files, log, regex, config, database,
                                                                         supplier, file, docservers, configurations,
                                                                         languages, datas['form_id'])
            datas = found_data_recursively(log, 'invoice_number', ocr, file, nb_pages, text_by_pages,
                                           invoice_number_class, datas, files, configurations, tesseract_function,
                                           convert_function)

        if 'firstname_lastname' in system_fields_to_find and workflow_settings['input']['apply_process']:
            log.debug('Search for contact name in document using AI model')
            log.debug('[CONTACT_AI] firstname_lastname : image used for AI = ' + str(files.jpg_name))
            image = None
            if current_app.config['CONTACT_MODEL']:
                image = files.jpg_name
            name_class = find_name.FindName(ocr, log, docservers, supplier, files, database, regex, datas['form_id'], file, current_app.config['CONTACT_MODEL'], image)
            datas = found_data_recursively(log, 'firstname_lastname', ocr, file, nb_pages, text_by_pages,
                                       name_class, datas, files, configurations, tesseract_function,
                                       convert_function)

        if 'document_date' in system_fields_to_find:
            log.debug('Search for document date in document')
            date_class = find_date.FindDate(ocr, log, regex, configurations, files, supplier, database, file, docservers,
                                            languages, datas['form_id'])
            datas = found_data_recursively(log, 'document_date', ocr, file, nb_pages, text_by_pages, date_class,
                                           datas, files, configurations, tesseract_function, convert_function)

        if 'document_due_date' in system_fields_to_find:
            log.debug('Search for document due date in document')
            due_date_class = find_due_date.FindDueDate(ocr, log, regex, configurations, files, supplier, database, file, docservers,
                                                       languages, datas['form_id'])
            datas = found_data_recursively(log, 'document_due_date', ocr, file, nb_pages, text_by_pages,
                                           due_date_class, datas, files, configurations, tesseract_function,
                                           convert_function)

        if 'quotation_number' in system_fields_to_find:
            log.debug('Search for quotation number in document')
            quotation_number_class = find_quotation_number.FindQuotationNumber(ocr, files, log, regex, config, database,
                                                                               supplier, file, docservers,
                                                                               configurations, datas['form_id'], languages)
            datas = found_data_recursively(log, 'quotation_number', ocr, file, nb_pages, text_by_pages,
                                           quotation_number_class, datas, files, configurations, tesseract_function,
                                           convert_function)

        if 'delivery_number' in system_fields_to_find:
            log.debug('Search for delivery number in document')
            delivery_number_class = find_delivery_number.FindDeliveryNumber(ocr, files, log, regex, config, database, supplier, file,
                                                                            docservers, configurations, datas['form_id'])
            datas = found_data_recursively(log, 'delivery_number', ocr, file, nb_pages, text_by_pages,
                                           delivery_number_class, datas, files, configurations, tesseract_function,
                                           convert_function)

        if 'footer' in system_fields_to_find:
            log.debug('Search for footer information in document')
            footer_class = find_footer.FindFooter(ocr, log, regex, config, files, database, supplier, file,
                                                  ocr.footer_text, docservers, datas['form_id'])
            if supplier and 'get_only_raw_footer' in supplier[2] and supplier[2]['get_only_raw_footer'] in [True, 'True']:
                footer_class = find_footer_raw.FindFooterRaw(ocr, log, regex, config, files, database, supplier, file, ocr.footer_text,
                                                             docservers, datas['form_id'])

            footer = footer_class.run()
            if not footer and nb_pages > 1:
                footer_class.target = 'full'
                footer_class.text = ocr.last_text
                footer_class.nb_pages = nb_pages
                footer_class.is_last_page = True
                footer_class.rerun = False
                footer_class.rerun_as_text = False
                footer = footer_class.run()
                if footer:
                    if len(footer) == 4:
                        footer[3] = nb_pages
                    else:
                        footer.append(nb_pages)
                i = 0
                tmp_nb_pages = nb_pages
                while not footer:
                    tmp_nb_pages = tmp_nb_pages - 1
                    if i == 3 or int(tmp_nb_pages) == 1 or nb_pages == 1:
                        break

                    log.debug('Search footer in page ' + str(tmp_nb_pages))
                    log.debug('Convert document to images and extract text using OCR for page ' + str(tmp_nb_pages))
                    convert(file, files, ocr, tmp_nb_pages, tesseract_function, convert_function, True)
                    _file = files.custom_file_name
                    image = files.open_image_return(_file)
                    text = ocr.line_box_builder(image)

                    footer_class.text = text
                    footer_class.target = 'full'
                    footer_class.nb_pages = tmp_nb_pages
                    footer = footer_class.run()
                    if not footer:
                        improved_image = files.improve_image_detection(_file)
                        image = files.open_image_return(improved_image)
                        text = ocr.line_box_builder(image)
                        footer_class.text = text
                        footer = footer_class.run()
                    i += 1

            if footer:
                if footer[0]:
                    datas['datas'].update({'no_rate_amount': footer[0][0]})
                    datas['datas'].update({'total_ht': footer[0][0]})
                    if len(footer[0]) > 1:
                        datas['positions'].update({'no_rate_amount': files.reformat_positions(footer[0][1])})
                        datas['positions'].update({'total_ht': files.reformat_positions(footer[0][1])})
                        if 'page' in footer[0][1]:
                            try:
                                datas['pages'].update({'no_rate_amount': footer[0][1]['page']})
                                datas['pages'].update({'total_ht': footer[0][1]['page']})
                            except (TypeError, json.decoder.JSONDecodeError):
                                if footer[3]:
                                    datas['pages'].update({'no_rate_amount': footer[3]})
                                    datas['pages'].update({'total_ht': footer[3]})
                        elif footer[3]:
                            datas['pages'].update({'no_rate_amount': footer[3]})
                            datas['pages'].update({'total_ht': footer[3]})
                    datas['datas'].update({'taxes_count': 1})
                    datas['datas'].update({'lines_count': 0})
                if footer[1]:
                    datas['datas'].update({'total_ttc': footer[1][0]})
                    if len(footer[1]) > 1:
                        datas['positions'].update({'total_ttc': files.reformat_positions(footer[1][1])})
                        if 'page' in footer[1][1]:
                            try:
                                datas['pages'].update({'total_ttc': footer[1][1]['page']})
                            except (TypeError, json.decoder.JSONDecodeError):
                                if footer[3]:
                                    datas['pages'].update({'total_ttc': footer[3]})
                        elif footer[3]:
                            datas['pages'].update({'total_ttc': footer[3]})
                if footer[2]:
                    datas['datas'].update({'vat_rate': footer[2][0]})
                    if len(footer[2]) > 1:
                        datas['positions'].update({'vat_rate': files.reformat_positions(footer[2][1])})
                        if 'page' in footer[2][1]:
                            try:
                                datas['pages'].update({'vat_rate': footer[2][1]['page']})
                            except (TypeError, json.decoder.JSONDecodeError):
                                if footer[3]:
                                    datas['pages'].update({'vat_rate': footer[3]})
                        elif footer[3]:
                            datas['pages'].update({'vat_rate': footer[3]})
                if footer[4]:
                    datas['datas'].update({'vat_amount': footer[4][0]})
                    datas['datas'].update({'total_vat': footer[4][0]})
                    if len(footer[4]) > 1:
                        datas['positions'].update({'vat_amount': files.reformat_positions(footer[4][1])})
                        datas['positions'].update({'total_vat': files.reformat_positions(footer[4][1])})
                        if 'page' in footer[4][1]:
                            try:
                                datas['pages'].update({'vat_amount': footer[4][1]['page']})
                                datas['pages'].update({'total_vat': footer[4][1]['page']})
                            except (TypeError, json.decoder.JSONDecodeError):
                                if footer[3]:
                                    datas['pages'].update({'vat_amount': footer[3]})
                                    datas['pages'].update({'total_vat': footer[3]})
                        elif footer[3]:
                            datas['pages'].update({'vat_amount': footer[3]})
                            datas['pages'].update({'total_vat': footer[3]})

        if 'currency' in system_fields_to_find:
            log.debug('Search for currency in document')
            currency_class = find_currency.FindCurrency(ocr, log, regex, files, supplier, database, file, docservers,
                                                        datas['form_id'])
            datas = found_data_recursively(log, 'currency', ocr, file, nb_pages, text_by_pages, currency_class,
                                           datas, files, configurations, tesseract_function, convert_function)

        if 'subject' in system_fields_to_find:
            log.debug('Search for subject in document')
            subject_class = find_subject.FindSubject(ocr, log, regex, files, supplier, database, file, docservers,
                                                     datas['form_id'])
            datas = found_data_recursively(log, 'subject', ocr, file, nb_pages, text_by_pages, subject_class,
                                           datas, files, configurations, tesseract_function, convert_function)

    if 'currency' not in datas['datas'] or not datas['datas']['currency']:
        if supplier and 'default_currency' in supplier[2] and supplier[2]['default_currency']:
            log.debug('Currency not found in document but default currency found for supplier, set it as document currency')
            datas['datas'].update({'currency': supplier[2]['default_currency']})

    if 'datas' in args and args['datas']:
        for data in args['datas']:
            if args['datas'][data]:
                datas['pages'][data] = 0
                datas['positions'][data] = ''
                datas['datas'][data] = args['datas'][data]

    is_mail = False
    if 'isMail' in args and args['isMail']:
        is_mail = args['isMail']

    log.debug('Is mail : ' + str(is_mail))

    full_jpg_filename = str(uuid.uuid4())
    file = files.move_to_docservers(docservers, file, is_mail=is_mail)
    files.move_to_docservers_image(docservers['VERIFIER_IMAGE_FULL'], files.jpg_name, full_jpg_filename + '-001.jpg',
                                   copy=True, rotate=True)
    files.move_to_docservers_image(docservers['VERIFIER_THUMB'], files.jpg_name, full_jpg_filename + '-001.jpg',
                                   copy=True, compress=True)

    log.debug('Thumbnails and full image moved to docservers successfully')
    log.debug('Docserver paths  : ')
    log.debug(' - Original doc :  ' + file)
    log.debug(' - Thumbnail : ' + docservers['VERIFIER_THUMB'] + '/' + full_jpg_filename + '-001.jpg')
    log.debug(' - Full image : ' + docservers['VERIFIER_IMAGE_FULL'] + '/' + full_jpg_filename + '-001.jpg')

    allow_auto = False
    if workflow_settings and (workflow_settings['process']['use_interface']
                              and workflow_settings['process']['allow_automatic_validation']):
        allow_auto = True
        for field in workflow_settings['process']['system_fields']:
            if field == 'contact' and supplier:
                continue
            if field == 'footer' and footer:
                continue
            if field in datas['datas'] and datas['datas'][field]:
                continue
            allow_auto = False
            break

        if custom_fields_to_find:
            for field in workflow_settings['process']['custom_fields']:
                if 'custom_' + str(field) in datas['datas'] and datas['datas']['custom_' + str(field)]:
                    continue
                allow_auto = False
                break

    if (supplier and (allow_auto and not supplier[2]['skip_auto_validate'])) or allow_auto or not workflow_settings['input']['apply_process']:
        status = 'END'
        document_id = insert(args, files, database, datas, full_jpg_filename, file, original_file, supplier, status,
                             nb_pages, docservers, workflow_settings, log, allow_auto)
    else:
        status = 'NEW'
        document_id = insert(args, files, database, datas, full_jpg_filename, file, original_file, supplier, status,
                             nb_pages, docservers, workflow_settings, log, allow_auto)

        if supplier and supplier[2]['skip_auto_validate'] == 'True':
            log.info('Skip automatic validation for this supplier this time')
            database.update({
                'table': ['accounts_suppliers'],
                'set': {
                    'skip_auto_validate': 'False'
                },
                'where': ['vat_number = %s', 'status <> %s'],
                'data': [supplier[2]['vat_number'], 'DEL']
            })

    log.debug('Document inserted in database with status : ' + status)
    log.debug('Document ID : ' + str(document_id))

    args['document_id'] = document_id

    # Launch process scripting if present
    if config['GLOBAL']['allowwfscripting'].lower() == 'true':
        log.debug('Check if there is process scripting to execute')
        launch_script_verifier(workflow_settings, docservers, 'process', log, file, database, args, config, files, datas)

    # Execute outputs if necessary
    args['outputs'] = []
    document_data = database.select({
        'select': ['*'],
        'table': ['documents'],
        'where': ['id = %s'],
        'data': [document_id]
    })[0]

    if status == 'END' and 'form_id' in document_data and document_data['form_id']:
        log.info('All the usefull informations are found. Execute outputs action and end process')
        outputs = database.select({
            'select': ['outputs'],
            'table': ['form_models'],
            'where': ['id = %s'],
            'data': [document_data['form_id']]
        })

        if outputs:
            log.debug('Document is validated and has a form associated, execute outputs linked to form')
            args['outputs'] = []
            for output_id in outputs[0]['outputs']:
                log.debug('Execute output with id : ' + str(output_id))
                output_info = database.select({
                    'select': ['output_type_id', 'data', 'compress_type', 'ocrise'],
                    'table': ['outputs'],
                    'where': ['id = %s'],
                    'data': [output_id]
                })
                if output_info and supplier_lang_different:
                    _regex = database.select({
                        'select': ['regex_id', 'content'],
                        'table': ['regex'],
                        'where': ["lang in ('global', %s)"],
                        'data': [configurations['locale']]
                    })

                    for _r in _regex:
                        regex[_r['regex_id']] = _r['content']
                args['outputs'].append(execute_outputs(output_info[0], log, regex, document_data, database))
    elif workflow_settings and (not workflow_settings['process']['use_interface']
                                or not workflow_settings['input']['apply_process']):
        if 'output' in workflow_settings and workflow_settings['output']:
            args['outputs'] = []
            document_data['status'] = 'NO_INTERFACE'
            for output_id in workflow_settings['output']['outputs_id']:
                if output_id:
                    output_info = database.select({
                        'select': ['output_type_id', 'data', 'compress_type', 'ocrise'],
                        'table': ['outputs'],
                        'where': ['id = %s'],
                        'data': [output_id]
                    })
                    if output_info:
                        args['outputs'].append(execute_outputs(output_info[0], log, regex, document_data, database))

    if (status == 'END') or (workflow_settings and (not workflow_settings['process']['use_interface'] or
                                                    not workflow_settings['input']['apply_process'])):
        # Launch outputs scripting if present
        if config['GLOBAL']['allowwfscripting'].lower() == 'true':
            log.debug('Check if there is output scripting to execute')
            launch_script_verifier(workflow_settings, docservers, 'output', log, file, database, args, config, files)
    return document_id
