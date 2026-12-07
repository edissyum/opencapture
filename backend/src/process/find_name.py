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

import re
import json
from thefuzz import fuzz
from ..classes.Files import Files
from .find_contact import normalize_contact, run_inference
from ..functions import search_by_positions, search_custom_positions


def find_without_civility(splitted_line, name):
    firstname = lastname = None
    if len(name) >= 4 and 2 <= len(splitted_line) <= 3:
        if fuzz.ratio(splitted_line[0].lower(), name.lower()) >= 80:
            firstname = splitted_line[0].title()
            lastname = splitted_line[1].title()
            if lastname.lower() in ['de', 'el', 'da', 'le'] and len(splitted_line) == 3:
                lastname += ' ' + splitted_line[2].title()
            if lastname.isnumeric() or firstname.isnumeric() or len(lastname) < 3 or len(firstname) < 3:
                lastname = None
                firstname = None
        elif fuzz.ratio(splitted_line[1].lower(), name.lower()) >= 80:
            firstname = splitted_line[1].title()
            lastname = splitted_line[0].title()
            if lastname.isnumeric() or firstname.isnumeric() or len(lastname) < 3 or len(firstname) < 3:
                lastname = None
                firstname = None
    return {'firstname': firstname, 'lastname': lastname}


class FindName:
    def __init__(self, ocr, log, docservers, supplier, files, database, regex, form_id, file, contact_model, image):
        self.ocr = ocr
        self.log = log
        self.nb_page = 1
        self.file = file
        self.files = files
        self.regex = regex
        self.image = image
        self.text = ocr.text
        self.names_list = []
        self.improved = False
        self.form_id = form_id
        self.supplier = supplier
        self.database = database
        self.custom_page = False
        self.docservers = docservers
        self.contact_model = contact_model
        self.ai_contact_checked = False
        self.footer_text = ocr.footer_text
        self.header_text = ocr.header_text

    def return_results(self, firstname, lastname, line, is_footer=False, name=None):
        position = self.files.reformat_positions(line.position)
        if is_footer:
            position = self.files.return_position_with_ratio(line, 'footer')
            position = self.files.reformat_positions(position)

        if firstname and lastname:
            if lastname.isnumeric() or firstname.isnumeric() or len(lastname) < 3 or len(firstname) < 3:
                return False

            if name and firstname[:len(name)].lower() != name.lower():
                return False

            self.log.info('Firstname and lastname found : ' + firstname + ' ' + lastname)
            firstname = re.sub('[}{|[\\]()]', '', firstname)
            lastname = re.sub('[}{|[\\]()]', '', lastname)
            return [
                {'firstname': firstname, 'lastname': lastname},
                {
                    'firstname': position,
                    'lastname': position
                },
                self.nb_page
            ]
        elif firstname:
            firstname = re.sub('[}{|[\\]()]', '', firstname)
            self.log.info('Firstname found : ' + firstname)
            return [
                {'firstname': firstname},
                {'firstname': position},
                self.nb_page
            ]
        elif lastname:
            lastname = re.sub('[}{|[\\]()]', '', lastname)
            self.log.info('Lastname found : ' + lastname)
            return [
                {'lastname': lastname},
                {'lastname': position},
                self.nb_page
            ]
        return False

    def run(self):
        firstname = lastname = ''

        if self.contact_model is None:
            self.log.debug('[CONTACT_AI] FindName: no contact model loaded (CONTACT_MODEL is None), AI skipped')
        elif self.ai_contact_checked:
            self.log.debug(f'[CONTACT_AI] FindName: AI already run for this document, skipped '
                           f'(page {self.nb_page}, improved={self.improved}, custom_page={self.custom_page})')

        if self.contact_model is not None and not self.ai_contact_checked:
            self.ai_contact_checked = True
            self.log.info('Using AI model to detect firstname and lastname. Only in first page.')
            self.log.debug(f'[CONTACT_AI] FindName: image={self.image!r}, model={self.contact_model!r}')
            contact_data = normalize_contact(run_inference(self.image, self.log), self.log)

            if 'firstname' in contact_data:
                firstname = contact_data['firstname'].capitalize()
            if 'lastname' in contact_data:
                lastname = contact_data['lastname'].upper()
            self.log.debug(f'[CONTACT_AI] FindName: AI firstname={firstname!r}, lastname={lastname!r}, '
                           f'company={contact_data.get("company")!r}')

            if firstname and lastname:
                self.log.info('Firstname and lastname found : ' + firstname + ' ' + lastname)
                return [{'firstname': firstname, 'lastname': lastname}, {}, self.nb_page]

            if firstname or lastname:
                self.log.debug('[CONTACT_AI] FindName: partial result kept (only firstname or lastname)')
                return [{key: value for key, value in (('firstname', firstname), ('lastname', lastname))
                         if value}, {}, self.nb_page]

            if 'company' in contact_data:
                self.log.info('Lastname and firstname not found, using company name as lastname : ' +
                              contact_data['company'])
                lastname = contact_data['company'].upper()
                return [{'lastname': lastname}, {}, self.nb_page]

            self.log.debug('[CONTACT_AI] FindName: nothing found by the AI, falling back to names referential')

        if not firstname and not lastname:
            self.log.info('Searching firstname and lastname using names referential.')
            if self.supplier:
                firstname = lastname = None
                firstname_position = lastname_position = None

                firstname_search = search_by_positions(self.supplier, 'firstname', self.ocr, self.files, self.database,
                                                       self.form_id, self.log)
                if firstname_search and firstname_search[0]:
                    firstname = firstname_search[0]
                    firstname_position = json.loads(firstname_search[1])
                    del firstname_position['ocr_from_user']

                lastname_search = search_by_positions(self.supplier, 'lastname', self.ocr, self.files, self.database,
                                                      self.form_id, self.log)
                if lastname_search and lastname_search[0]:
                    lastname = lastname_search[0]
                    lastname_position = json.loads(lastname_search[1])
                    del lastname_position['ocr_from_user']

                if firstname and lastname:
                    firstname = re.sub('[}{|[\\]()]', '', firstname)
                    lastname = re.sub('[}{|[\\]()]', '', lastname)
                    return [
                        {'firstname': firstname, 'lastname': lastname},
                        {
                            'firstname': Files.reformat_positions(firstname_position),
                            'lastname': Files.reformat_positions(lastname_position)
                        },
                        self.nb_page
                    ]

                if not self.custom_page:
                    firstname = lastname = None
                    firstname_position = lastname_position = None

                    position = self.database.select({
                        'select': [
                            "positions -> '" + str(self.form_id) + "' -> 'firstname' as firstname_position",
                            "pages -> '" + str(self.form_id) + "' -> 'firstname' as firstname_page",
                            ],
                        'table': ['accounts_supplier'],
                        'where': ['vat_number = %s', 'status <> %s'],
                        'data': [self.supplier[0], 'DEL']
                    })

                    if position and position[0]['firstname_position'] not in [False, 'NULL', '', None]:
                        position = position[0]
                        data = {'position': position['firstname_position'], 'regex': None, 'target': 'full',
                                'page': position['firstname_page']}
                        text, position = search_custom_positions(data, self.ocr, self.files, self.regex, self.file,
                                                                 self.docservers)
                        try:
                            position = json.loads(position)
                        except TypeError:
                            pass

                        if text != '':
                            firstname = text
                            firstname_position = position
                            if 'ocr_from_user' in firstname_position:
                                del firstname_position['ocr_from_user']

                    position = self.database.select({
                        'select': [
                            "positions -> '" + str(self.form_id) + "' -> 'lastname' as lastname_position",
                            "pages -> '" + str(self.form_id) + "' -> 'lastname' as lastname_page",
                            ],
                        'table': ['accounts_supplier'],
                        'where': ['vat_number = %s', 'status <> %s'],
                        'data': [self.supplier[0], 'DEL']
                    })

                    if position and position[0]['lastname_position'] not in [False, 'NULL', '', None]:
                        position = position[0]
                        data = {'position': position['lastname_position'], 'regex': None, 'target': 'full',
                                'page': position['lastname_page']}
                        text, position = search_custom_positions(data, self.ocr, self.files, self.regex, self.file,
                                                                 self.docservers)
                        try:
                            position = json.loads(position)
                        except TypeError:
                            pass

                        if text != '':
                            lastname = text
                            lastname_position = position
                            if 'ocr_from_user' in lastname_position:
                                del lastname_position['ocr_from_user']

                    if firstname and lastname:
                        firstname = re.sub('[}{|[\\]()]', '', firstname)
                        lastname = re.sub('[}{|[\\]()]', '', lastname)
                        return [
                            {'firstname': firstname, 'lastname': lastname},
                            {
                                'firstname': Files.reformat_positions(firstname_position),
                                'lastname': Files.reformat_positions(lastname_position)
                            },
                            self.nb_page
                        ]

            names_referential = self.docservers['REFERENTIALS_PATH'] + 'LISTE_PRENOMS.csv'

            text_cpt = 0
            for text in [self.text, self.header_text, self.footer_text]:
                with open(names_referential, 'r', encoding='utf-8') as _f:
                    for name in _f.readlines():
                        name = name.strip()
                        for line in text:
                            if name.lower() in line.content.lower():
                                fixed_line = re.sub(r"([:/!?“\"'‘\]\[&£€+°;@_])", ' ', line.content,
                                                    flags=re.IGNORECASE)
                                fixed_line = re.sub(r"(M,)", 'M.', fixed_line, flags=re.IGNORECASE)
                                fixed_line = re.sub(r"(MR,)", 'MR.', fixed_line, flags=re.IGNORECASE)
                                fixed_line = re.sub(r"(MME,)", 'MME.', fixed_line, flags=re.IGNORECASE)
                                fixed_line = re.sub(r"(MMF,)", 'MMF.', fixed_line, flags=re.IGNORECASE)
                                fixed_line = re.sub(r"(MLE,)", 'MLE.', fixed_line, flags=re.IGNORECASE)
                                fixed_line = re.sub(r"(MLLE,)", 'MLLE.', fixed_line, flags=re.IGNORECASE)
                                fixed_line = re.sub(r"(,)", '', fixed_line, flags=re.IGNORECASE)
                                fixed_line = re.sub(r"(\.{2,})", ' ', fixed_line, flags=re.IGNORECASE)

                                civility_regex = r"(DOCTEUR|MONSIEUR|MR|M\.|MM(E|F)|MLLE|ML(E)?|MADAME|MADEMOISELLE|MR(/|-)MM(E|F)|MM(E|F)(/|-)MR|M)"
                                civility = re.findall(civility_regex, fixed_line, flags=re.IGNORECASE)
                                splitted_line = list(filter(None, fixed_line.split(' ')))

                                if civility:
                                    cpt = 0
                                    for word in splitted_line:
                                        firstname = lastname = None
                                        match_civility = re.match(r"^" + civility_regex + "$", word,
                                                                  flags=re.IGNORECASE)
                                        if match_civility:
                                            if len(splitted_line) > cpt + 2:
                                                if fuzz.ratio(splitted_line[cpt + 1].lower(), name.lower()) >= 80:
                                                    firstname = splitted_line[cpt + 1].title()
                                                    lastname = splitted_line[cpt + 2].title()
                                                    if lastname.lower() in ['de', 'el', 'da', 'le'] and len(
                                                            splitted_line) > cpt + 3:
                                                        lastname += ' ' + splitted_line[cpt + 3].title()
                                                elif fuzz.ratio(splitted_line[cpt + 2].lower(), name.lower()) >= 80 or \
                                                        (len(splitted_line) > cpt + 3 and splitted_line[cpt + 3].lower()):
                                                    lastname = splitted_line[cpt + 1].title()
                                                    if lastname.lower() in ['de', 'el', 'da', 'le'] and len(
                                                            splitted_line) > cpt + 3:
                                                        lastname += ' ' + splitted_line[cpt + 2].title()
                                                        firstname = splitted_line[cpt + 3].title()
                                                    else:
                                                        firstname = splitted_line[cpt + 2].title()

                                            res = self.return_results(firstname, lastname, line, text_cpt == 2, name)
                                            if res:
                                                return res
                                        cpt += 1
                                else:
                                    res = find_without_civility(splitted_line, name)
                                    if res['firstname'] and res['lastname']:
                                        res = self.return_results(res['firstname'], res['lastname'], line, text_cpt == 2)
                                        if res:
                                            return res
                if self.improved:
                    for line in text:
                        fixed_line = re.sub(r"([:/!?“\"'‘\]\[&£€+°;@])", '', line.content,
                                            flags=re.IGNORECASE)
                        society_regex = r"(E(\.)?(A|U)(\.)?R(\.)?L|S(\.)?A(\.)?R(\.)?L|S(\.)?A(\.)?S)"
                        society = re.findall(society_regex, fixed_line, flags=re.IGNORECASE)
                        if society:
                            fixed_line = re.sub(r'INTITUL[EÉ]\s*DU\s*COMPTE', '', fixed_line, flags=re.IGNORECASE)
                            splitted_line = list(filter(None, fixed_line.split(' ')))
                            for word in splitted_line:
                                match_society = re.match(r"^" + society_regex + "$", word, flags=re.IGNORECASE)
                                if match_society:
                                    lastname = word
                                    firstname = ''
                                    for word_bis in splitted_line:
                                        if word_bis != lastname:
                                            firstname += word_bis + ' '
                                    firstname = firstname.strip()
                                    res = self.return_results(firstname, lastname, line, text_cpt == 2)
                                    if res:
                                        return res
                    text_cpt += 1

        return {'firstname': firstname, 'lastname': lastname}, {}, self.nb_page
