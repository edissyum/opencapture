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

 @dev : Nathan Cheval <nathan.cheval@outlook.fr> */

import { Component, OnInit, ChangeDetectionStrategy } from '@angular/core';
import { FormControl, FormGroup, Validators } from '@angular/forms';
import { CdkDragDrop, moveItemInArray, transferArrayItem } from '@angular/cdk/drag-drop';
import { environment } from  "../../../env";
import { catchError, finalize, tap } from "rxjs/operators";
import { of } from "rxjs";
import { HttpClient } from "@angular/common/http";
import { Router } from "@angular/router";
import { AuthService } from "../../../../services/auth.service";
import { UserService } from "../../../../services/user.service";
import { _, TranslateService } from "@ngx-translate/core";
import { NotificationService } from "../../../../services/notifications/notifications.service";
import { SettingsService } from "../../../../services/settings.service";
import { PrivilegesService } from "../../../../services/privileges.service";
import { ConfirmDialogComponent } from "../../../../services/confirm-dialog/confirm-dialog.component";
import { MatDialog } from "@angular/material/dialog";
import { remove } from "remove-accents";

@Component({
    selector: 'app-custom-fields',
    templateUrl: './custom-fields.component.html',
    styleUrls: ['./custom-fields.component.scss'],
    changeDetection: ChangeDetectionStrategy.Eager,
    standalone: false
})
export class CustomFieldsComponent implements OnInit {
    update                    : boolean       = false;
    loading                   : boolean       = true;
    isSplitter                : boolean       = false;
    inactiveFields            : any[]         = [];
    activeFields              : any[]         = [];
    selectOptions             : any[]         = [];
    inactiveOrActive          : string        = '';
    regexResult               : string        = '';
    regexControl              : FormControl   = new FormControl();
    regexTestControl          : FormControl   = new FormControl();
    regexRemoveSpaces         : FormControl   = new FormControl();
    regexCharMinControl       : FormControl   = new FormControl();
    regexRemoveSpecialChar    : FormControl   = new FormControl();
    regexRemoveKeyWord        : FormControl   = new FormControl();
    regexRemoveKeyWordControl : FormControl   = new FormControl();
    regexFormat               : FormControl   = new FormControl();
    conditionalControl        : FormControl   = new FormControl();
    formats                   : any[]         = [
        {
            'id': 'text',
            'label': this.translate.instant('FORMATS.text')
        },
        {
            'id': 'date',
            'label': this.translate.instant('FORMATS.date')
        },
        {
            'id': 'number_float',
            'label': this.translate.instant('FORMATS.number')
        },
        {
            'id': 'amount',
            'label': this.translate.instant('FORMATS.amount')
        },
        {
            'id': 'luhn_algorithm',
            'label': this.translate.instant('FORMATS.luhn_algorithm')
        },
        {
            'id': 'iban',
            'label': this.translate.instant('FORMATS.iban')
        },
        {
            'id': 'adeli',
            'label': this.translate.instant('FORMATS.adeli')
        }
    ];
    updateCustomId            : any;
    form!                     : FormGroup;
    parent                    : any[]         = [
        {
            'id': 'verifier',
            'label': this.translate.instant('HOME.verifier')
        },
        {
            'id': 'splitter',
            'label': this.translate.instant('HOME.splitter')
        }
    ];
    addFieldInputs            : any[]         = [
        {
            field_id    : 'label_short',
            controlType : 'text',
            control     : new FormControl('', Validators.required),
            label       : this.translate.instant('HEADER.label_short'),
            autoComplete: [],
            required    : true
        },
        {
            field_id    : 'label',
            controlType : 'text',
            control     : new FormControl('', Validators.required),
            label       : this.translate.instant('HEADER.label'),
            autoComplete: [],
            required    : true
        },
        {
            field_id    : 'module',
            controlType : 'dropdown',
            control     : new FormControl('', Validators.required),
            label       : this.translate.instant('CUSTOM-FIELDS.module'),
            options     : [
                { key: 'verifier', value: this.translate.instant('HOME.verifier') },
                { key: 'splitter', value: this.translate.instant('HOME.splitter') }
            ],
            required: true,
            autoComplete: []
        },
        {
            field_id    : 'type',
            controlType : 'dropdown',
            control     : new FormControl('', Validators.required),
            label       : this.translate.instant('CUSTOM-FIELDS.type'),
            options     : [
                { key: 'text', value: this.translate.instant('FORMATS.text'), show: true },
                { key: 'regex', value: this.translate.instant('FORMATS.regex'), show: true },
                { key: 'date', value: this.translate.instant('FORMATS.date'), show: true },
                { key: 'textarea', value: this.translate.instant('FORMATS.textarea'), show: true },
                { key: 'select', value: this.translate.instant('FORMATS.select'), show: true },
                { key: 'checkbox', value: this.translate.instant('CUSTOM-FIELDS.checkbox'), show: true }
            ],
            autoComplete: [],
            required    : true
        },
        {
            field_id    : 'metadata_key',
            controlType : 'text',
            control     : new FormControl(),
            label       : this.translate.instant('SETTINGS.autocomplete'),
            limit       : 'splitter',
            autoComplete: [
                { key: '', value: this.translate.instant('SPLITTER.other') },
                { key: 'SEPARATOR_MEM', value: this.translate.instant('SPLITTER.separator_mem') },
                { key: 'SEPARATOR_META1', value: this.translate.instant('SPLITTER.separator_meta1') },
                { key: 'SEPARATOR_META2', value: this.translate.instant('SPLITTER.separator_meta2') },
                { key: 'SEPARATOR_META3', value: this.translate.instant('SPLITTER.separator_meta3') }
            ],
            required    : false,
            class       : ""
        }
    ];
    unallowedFields           : any[]         = ['vat_rate', 'vat_amount', 'no_rate_amount', 'description', 'line_ht',
        'unit_price', 'quantity'];

    constructor(
        public router: Router,
        private http: HttpClient,
        private dialog: MatDialog,
        public userService: UserService,
        private authService: AuthService,
        public translate: TranslateService,
        private notify: NotificationService,
        public serviceSettings: SettingsService,
        public privilegesService: PrivilegesService
    ) {}

    ngOnInit(): void {
        this.serviceSettings.init();
        this.retrieveCustomFields();
        this.form = this.toFormGroup();
        this.addFieldInputs.forEach((element: any) => {
            if (element.field_id === 'label_short') {
                element.control.valueChanges.subscribe((value: any) => {
                    if (value.match(/[\u00C0-\u017F]/gi) !== null) {
                        element.control.setValue(remove(value));
                    }

                    if (value.match(/[^a-zA-Z0-9\-_]/g) !== null) {
                        element.control.setValue(value.replace(/[^a-zA-Z0-9\-_]/g, ""));
                    }
                });
            }
        });
    }

    dropCustomField(event: CdkDragDrop<string[]>) {
        if (event.previousContainer === event.container) {
            moveItemInArray(event.container.data, event.previousIndex, event.currentIndex);
        } else {
            this.enableCustomField(event.previousContainer.data, event.container.data, event.previousIndex, event.currentIndex);
        }
    }

    toFormGroup() {
        const group: any = {};
        this.addFieldInputs.forEach(input => {
            group[input.field_id] = input.required ? new FormControl(input.value || '', Validators.required)
                : new FormControl(input.value || '');
        });
        return new FormGroup(group);
    }

    checkCharMin() {
        if (this.regexCharMinControl.value && this.regexCharMinControl.value.match(/^[0-9]+$/) === null) {
            this.regexCharMinControl.setValue(this.regexCharMinControl.value.replace(/[^0-9]/g, ""));
        }
    }

    checkRegex() {
        if (this.regexTestControl.value && this.regexControl.value && this.regexControl.value !== '\\') {
            const regex = new RegExp(this.regexControl.value, 'gi');
            this.regexResult = this.regexTestControl.value.replace(regex, function(str: any) {
                if (str) {
                    return '<span class="text-white bg-green-400 p-1">' + str + '</span>';
                }
                return str;
            });
            if (this.regexRemoveKeyWord.value && this.regexRemoveKeyWordControl.value) {
                const regex = new RegExp(this.regexRemoveKeyWordControl.value, 'gi');
                const tmp = this.regexTestControl.value.match(regex);
                if (tmp === null) {
                    return;
                }
                this.regexResult = this.regexResult.replace('<span class="text-white bg-green-400 p-1">', '');
                this.regexResult = this.regexResult.replace('</span>', '');
                const colored = '<span class="text-white bg-green-400 p-1">' + this.regexResult.replace(tmp, '') + '</span>';
                this.regexResult = tmp + colored;
            }
        }
    }

    moveToActive(index: number) {
        this.enableCustomField(this.inactiveFields, this.activeFields, index, this.activeFields.length);
    }

    moveToInactive(index: number) {
        this.enableCustomField(this.activeFields, this.inactiveFields, index, this.inactiveFields.length);
    }

    displayInput(input: any) {
        let _return = false;
        if (input.limit) {
            this.addFieldInputs.forEach((element: any) => {
                if (element.field_id === 'module') {
                    if (element.control.value === input.limit) {
                        _return = true;
                    }
                }
            });
        }
        this.isSplitter = _return;
        return _return;
    }

    retrieveCustomFields() {
        this.loading        = true;
        this.activeFields   = [];
        this.inactiveFields = [];
        let newField;
        this.http.get(environment['url'] + '/ws/customFields/list', {headers: this.authService.headers}).pipe(
            tap((data: any) => {
                data['customFields'].forEach((field: any) => {
                    newField = {
                        'id'            : field.id,
                        'label_short'   : field.label_short,
                        'module'        : field.module,
                        'label'         : field.label,
                        'type'          : field.type,
                        'enabled'       : field.enabled,
                        'settings'      : field.settings,
                        'metadata_key'  : field.metadata_key
                    };
                    field.enabled ? this.activeFields.push(newField) : this.inactiveFields.push(newField);
                });
            }),
            finalize(() => this.loading = false),
            catchError((err: any) => {
                console.debug(err);
                this.notify.handleErrors(err);
                return of(false);
            })
        ).subscribe();
    }

    moduleSelected() {
        let moduleSelected = false;
        this.addFieldInputs.forEach((element: any) => {
            if (element.field_id === 'module') {
                moduleSelected = element.control.value !== '';
                this.addFieldInputs.forEach((field: any) => {
                    if (field.field_id === 'type') {
                        const checkboxfield = field.options.filter((option: any) => option.key === 'checkbox')[0];
                        checkboxfield.show = element.control.value !== 'verifier';
                    }
                });
            }
        });
        return moduleSelected;
    }

    addSelectOption() {
        const module = this.addFieldInputs.filter((field: any) => field.field_id === 'module')[0].control.value;

        this.selectOptions.push({
            idControl           : new FormControl(),
            labelControl        : new FormControl(),
            customFieldControl  : new FormControl(),
            customValueControl  : new FormControl()
        });
        this.selectOptions[this.selectOptions.length - 1].customFieldControl.values = this.activeFields.filter((field: any) => field.module === module);
    }

    displayChoicesList() {
        let _return = false;
        this.addFieldInputs.forEach((element: any) => {
            if (element.field_id === 'type') {
                if (element.control.value && (element.control.value === 'checkbox' || element.control.value === 'select')) {
                    _return = true;
                }
            }
        });
        return _return;
    }

    displayConditional() {
        let _return = false;
        this.addFieldInputs.forEach((element: any) => {
            if (element.field_id === 'type') {
                _return = element.control.value && element.control.value === 'select';
            }
        });
        return _return;
    }

    displayRegex() {
        let _return = false;
        this.addFieldInputs.forEach((element: any) => {
            if (element.field_id === 'type') {
                if (element.control.value && element.control.value === 'regex') {
                    _return = true;
                }
            }
        });
        return _return;
    }

    dropSelectOption(event: CdkDragDrop<string[]>) {
        moveItemInArray(this.selectOptions, event.previousIndex, event.currentIndex);
    }

    deleteSelectOption(optionIndex: number) {
        this.selectOptions.splice(optionIndex, 1);
    }

    addSelectOptionsToArgs(args: any) {
        args.options  = [];
        for (const option of this.selectOptions) {
            args.options.push({
                id                      : option.idControl.value,
                label                   : option.labelControl.value,
                conditional_custom_field: option.customFieldControl.value,
                conditional_custom_value: option.customValueControl.value
            });
        }
        return args;
    }

    addCustomField() {
        this.loading = true;
        let newField: any = {};
        newField = this.addSelectOptionsToArgs(newField);
        for (const field of this.addFieldInputs) {
            if (field.required && !field.control.value) {
                field.control.setErrors({'incorrect': true});
                this.loading = false;
                return;
            }
            newField[field.field_id] = field.control.value;
            if (this.unallowedFields.includes(newField.label_short)) {
                this.notify.error(this.translate.instant('CUSTOM-FIELDS.unallowed_fields'));
                this.loading = false;
                return;
            }
        }

        if (newField.type === 'regex') {
            newField.regex = {
                'format': this.regexFormat.value,
                'content': this.regexControl.value,
                'test': this.regexTestControl.value,
                'char_min': this.regexCharMinControl.value,
                'remove_spaces': this.regexRemoveSpaces.value,
                'remove_keyword': this.regexRemoveKeyWord.value,
                'remove_special_char': this.regexRemoveSpecialChar.value,
                'remove_keyword_value': this.regexRemoveKeyWordControl.value
            };
        }

        if (this.conditionalControl.value) {
            newField.conditional = this.conditionalControl.value;
        }

        this.http.post(environment['url'] + '/ws/customFields/add', newField, {headers: this.authService.headers}).pipe(
            tap((data: any) => {
                newField['id'] = data.id;
                this.retrieveCustomFields();
                this.notify.success(this.translate.instant('CUSTOM-FIELDS.field_added'));
                this.resetForm();
            }),
            catchError((err: any) => {
                this.loading = false;
                console.debug(err);
                this.notify.handleErrors(err);
                return of(false);
            })
        ).subscribe();
    }

    deleteCustom(customFieldId: number, activeOrInactive: string) {
        this.http.delete(environment['url'] + '/ws/customFields/delete/' + customFieldId, {headers: this.authService.headers}).pipe(
            tap(() => {
                this.notify.success(this.translate.instant('CUSTOM-FIELDS.deleted'));

                if (activeOrInactive === 'active') {
                    this.activeFields.forEach((element:any, index, object) => {
                        if (element.id === customFieldId) {
                            object.splice(index, 1);
                        }
                    });
                } else {
                    this.inactiveFields.forEach((element:any, index, object) => {
                        if (element.id === customFieldId) {
                            object.splice(index, 1);
                        }
                    });
                }
            }),
            catchError((err: any) => {
                console.debug(err);
                this.notify.handleErrors(err);
                return of(false);
            })
        ).subscribe();
    }

    deleteCustomField(customFieldId: number, activeOrInactive: string) {
        if (customFieldId) {
            this.http.get(environment['url'] + '/ws/customFields/customPresentsInForm/' + customFieldId, {headers: this.authService.headers}).pipe(
                tap((data: any) => {
                    if (data) {
                        let custom_label = '';
                        this.activeFields.forEach((element:any) => {
                            if (element.id === customFieldId) {
                                custom_label = element.label;
                            }
                        });
                        if (custom_label === '') {
                            this.inactiveFields.forEach((element:any) => {
                                if (element.id === customFieldId) {
                                    custom_label = element.label;
                                }
                            });
                        }

                        const dialogRef = this.dialog.open(ConfirmDialogComponent, {
                            data: {
                                confirmTitle        : this.translate.instant('CUSTOM-FIELDS.custom_exists'),
                                confirmText         : this.translate.instant('CUSTOM-FIELDS.confirm_delete', {custom_field: custom_label}),
                                confirmButton       : this.translate.instant('GLOBAL.delete'),
                                confirmButtonColor  : "warn",
                                cancelButton        : this.translate.instant('GLOBAL.cancel')
                            },
                            width: "600px"
                        });

                        dialogRef.afterClosed().subscribe((result: any) => {
                            if (result) {
                                this.deleteCustom(customFieldId, activeOrInactive);
                            }
                        });
                    } else {
                        this.deleteCustom(customFieldId, activeOrInactive);
                    }
                }),
                catchError((err: any) => {
                    console.debug(err);
                    this.notify.handleErrors(err);
                    return of(false);
                })
            ).subscribe();
        }
    }

    enableCustomField(oldList: any[], newList: any[], oldIndex: number, newIndex: number) {
        let updatedField = oldList[oldIndex];

        updatedField = {
            'id': updatedField['id'],
            'label_short': updatedField['label_short'],
            'module': updatedField['module'],
            'label': updatedField['label'],
            'type': updatedField['type'],
            'enabled': !updatedField['enabled'],
            'metadata_key': updatedField['metadata_key']
        };

        this.http.put(environment['url'] + '/ws/customFields/update', updatedField, {headers: this.authService.headers}).pipe(
            tap(() => {
                transferArrayItem(
                    oldList,
                    newList,
                    oldIndex,
                    newIndex,
                );
                this.notify.success(this.translate.instant('CUSTOM-FIELDS.field_updated'));
            }),
            catchError((err: any) => {
                console.debug(err);
                this.notify.handleErrors(err);
                return of(false);
            })
        ).subscribe();
    }

    updateCustomOnSubmit() {
        let updatedField : any = {};
        updatedField           = this.addSelectOptionsToArgs(updatedField);
        updatedField['id']     = this.updateCustomId;
        if (this.inactiveOrActive === 'active') {
            this.addFieldInputs.forEach((field: any) => {
                this.activeFields.forEach((element: any) => {
                    if (this.updateCustomId === element.id) {
                        element[field.field_id] = updatedField[field.field_id] = field.control.value;
                    }
                });
            });
            updatedField['enabled'] = true;
        } else {
            this.addFieldInputs.forEach((field: any) => {
                this.inactiveFields.forEach((element: any) => {
                    if (this.updateCustomId === element.id) {
                        element[field.field_id] = updatedField[field.field_id] = field.control.value;
                    }
                });
            });
            updatedField['enabled'] = false;
        }

        if (updatedField.type === 'regex') {
            updatedField.regex = {
                'format': this.regexFormat.value,
                'content': this.regexControl.value,
                'test': this.regexTestControl.value,
                'char_min' : this.regexCharMinControl.value,
                'remove_spaces': this.regexRemoveSpaces.value,
                'remove_keyword': this.regexRemoveKeyWord.value,
                'remove_special_char': this.regexRemoveSpecialChar.value,
                'remove_keyword_value': this.regexRemoveKeyWordControl.value
            };
        }

        if (this.conditionalControl.value) {
            updatedField.conditional = this.conditionalControl.value;
        }

        this.http.put(environment['url'] + '/ws/customFields/update', updatedField, {headers: this.authService.headers}).pipe(
            tap(() => {
                this.notify.success(this.translate.instant('CUSTOM-FIELDS.field_updated'));
                this.resetForm();
                this.retrieveCustomFields();
            }),
            catchError((err: any) => {
                console.debug(err);
                this.notify.handleErrors(err);
                return of(false);
            })
        ).subscribe();
    }

    updateCustomField(customField: any, activeOrInactive: string) {
        this.update = true;
        this.selectOptions = [];
        if (customField) {
            this.updateCustomId = customField.id;
            this.inactiveOrActive = activeOrInactive;
            this.addFieldInputs.forEach((element: any) => {
                element.control.setValue(customField[element.field_id]);
            });

            if (customField.settings.options) {
                for (const option of customField.settings.options) {
                    this.selectOptions.push({
                        'idControl'          : new FormControl(option.id),
                        'labelControl'       : new FormControl(option.label),
                        'customFieldControl' : new FormControl(option.conditional_custom_field),
                        'customValueControl' : new FormControl(option.conditional_custom_value)
                    });
                    this.selectOptions[this.selectOptions.length - 1].customFieldControl.values = this.activeFields.filter((field: any) => field.module === customField.module);
                }
            }

            if (customField.settings.regex) {
                this.regexFormat.setValue(customField.settings.regex.format);
                this.regexControl.setValue(customField.settings.regex.content);
                this.regexCharMinControl.setValue(customField.settings.regex.char_min);
                this.regexRemoveSpaces.setValue(customField.settings.regex.remove_spaces);
                this.regexRemoveKeyWord.setValue(customField.settings.regex.remove_keyword);
                this.regexRemoveSpecialChar.setValue(customField.settings.regex.remove_special_char);
                this.regexRemoveKeyWordControl.setValue(customField.settings.regex.remove_keyword_value);
            }

            this.conditionalControl.setValue(false);
            if (customField.settings.conditional) {
                this.conditionalControl.setValue(customField.settings.conditional);
            }
        }
    }

    resetForm() {
        this.regexFormat.setValue('');
        this.regexControl.setValue('');
        this.regexRemoveSpaces.setValue('');
        this.regexRemoveKeyWord.setValue('');
        this.regexCharMinControl.setValue('');
        this.regexRemoveSpecialChar.setValue('');
        this.regexRemoveKeyWordControl.setValue('');
        this.addFieldInputs.forEach((field: any) => {
            field.control.setValue('');
            field.control.setErrors(null);
        });
        this.selectOptions      = [];
        this.inactiveOrActive   = '';
        this.updateCustomId     = '';
        this.update             = false;
        this.conditionalControl.setValue('');
    }
}
