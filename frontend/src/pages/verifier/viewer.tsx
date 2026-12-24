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

import dayjs from "dayjs";
import { t } from "i18next";
import { Tooltip } from "react-tooltip";
import { useNavigate, useParams } from "react-router-dom";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Accordion, ActionIcon } from '@mantine/core';
import {
    ArrowLeft,
    ChevronLeft,
    ChevronRight,
    CircleAlert,
    Copy,
    Download,
    Edit,
    Eye,
    EyeOff,
    Paperclip,
    PenOff, Save,
    SquarePlus, Zap
} from "lucide-react";

import { SupplierEditor } from "../suppliers/editor";

import Input from "../../components/Input";
import { Button } from "../../components/Button";
import { Select } from "../../components/Select";
import ISOCalendar from "../../components/Calendar";
import { Loader } from "../../components/loader/Loader";
import { showToast } from "../../components/ToastProvider";
import { ZoomControl } from "../../components/ZoomControl";
import AutocompleteInput from "../../components/Autocomplete";
import { Annotator, type Region } from "../../components/Annotator";
import { AttachmentsList } from "../../components/attachments/list";

import { useUser } from "../../services/hooks/useUser";
import { AxiosApiCall } from "../../services/hooks/AxiosApiCall";
import { useFormFields } from "../../services/hooks/useFormFields";
import { useCustomFields } from "../../services/hooks/useCustomFields";
import { useHistoryLogger } from "../../services/hooks/useHistoryLogger";
import { useUnsavedChangesWarning } from "../../services/hooks/useUnsavedChangesWarning";

export function VerifierViewerPage() {
    const { get, post, put } = AxiosApiCall();
    const { documentId } = useParams<{ documentId: string }>();

    const [unSavedChanges, setUnSavedChanges] = useState(false);
    useUnsavedChangesWarning(unSavedChanges);

    const [readOnly, setReadOnly] = useState<boolean>(false);

    const [documentData, setDocumentData] = useState<any>(null);
    const [documentDataLoading, setDocumentDataLoading] = useState<boolean>(true);

    const [outputs, setOutputs] = useState<any[]>([]);
    const [currentForm, setCurrentForm] = useState<any>(null);
    const [currentWorkflow, setCurrentWorkflow] = useState<any>(null);

    const [formHasError, setFormHasError] = useState<boolean>(false);
    const [tmpDocumentData, setTmpDocumentData] = useState<any>(null);

    const [allSuppliers, setAllSuppliers] = useState<any[]>([]);
    const [suggestionsSuppliers, setSuggestionsSuppliers] = useState<any[]>([]);

    const [currentSupplier, setCurrentSupplier] = useState<any>(null);
    const [showSupplierEditor, setShowSupplierEditor] = useState(false);
    const [supplierExists, setSupplierExists] = useState<boolean>(false);
    const [supplierChanged, setSupplierChanged] = useState<boolean>(false);
    const [originalCurrentSupplier, setOriginalCurrentSupplier] = useState<any>(null);

    const [loadingOutputs, setLoadingOutputs] = useState<boolean>(true);
    const [loadingLinksMEM, setLoadingLinksMEM] = useState<boolean>(true);
    const [loadingUpdateRefuse, setLoadingUpdateRefuse] = useState<boolean>(false);
    const [loadingUpdateValidate, setLoadingUpdateValidate] = useState<boolean>(false);
    const [loadingUpdateData, setLoadingUpdateDocumentData] = useState<boolean>(false);

    const [errors, setErrors] = useState<{ [key: string]: string | null }>({});

    const [accountingPlan, setAccountingPlan] = useState<any[]>([]);
    const { customFields, loading: loadingCustom } = useCustomFields("verifier");
    const { formFields, civilities, loading: loadingFormFields } = useFormFields(documentData ? documentData.form_id : 0, 'verifier');

    const [fieldsZone, setFieldsZone] = useState(() => ([
        { id: "supplier", name: t('FORMS.supplier'), lines: [] as any[] },
        { id: "lines", name: t('VERIFIER.lines'), lines: [] as any[] },
        { id: "facturation", name: t('FORMS.facturation'), lines: [] as any[] },
        { id: "other", name: t('FORMS.other'), lines: [] as any[] }
    ]));
    const [disableFields, setDisableFields] = useState<boolean>(false);
    const [fieldsZoneFilled, setFieldsZoneFilled] = useState<boolean>(false);

    const patterns: any = {
        alphanum: '^[\\-?0-9a-zA-Z\\s\'’‘]*$',
        alphanum_extended: '^[\\-?0-9a-zA-Z\\/#,\\.\'’‘\\s\\(\\)\\[\\]_&°"%\\+:;€$£«»—]*$',
        alphanum_extended_with_accent: '^[\\-?0-9a-zA-Z\\u00C0-\\u017F\\/#,\'’‘\\.\\s\\(\\)\\[\\]_&°"%\\+:;€$£«»—]*$',
        number_int: '^[\\-?0-9]*$',
        number_float: '^[\\-?0-9]*([.][0-9]*)*$',
        char: '^[A-Za-z\\s]*$',
        email: '^[A-Za-z0-9._\\%+\\-]{1,64}@[A-Za-z0-9.\\-]+\\.[A-Za-z]{2,252}$'
    };

    const [pagesList, setPagesList] = useState<number[]>([]);
    const totalPages = useMemo(() => pagesList.length, [pagesList]);

    const [zoom, setZoom] = useState(100);
    const [attachmentsCount, setAttachmentsCount] = useState<number>(0);
    const [showAttachments, setShowAttachments] = useState<boolean>(false);
    const [indicatorsVisible, setIndicatorsVisible] = useState<boolean>(true);
    const [enableAttachments, setEnableAttachments] = useState<boolean>(true);

    const [regionsList, setRegionsList] = useState<any[]>([]);
    const [regionsChanged, setRegionsChanged] = useState(false);
    const [focusedField, setFocusedField] = useState<any>(null);

    const [currentPage, setCurrentPage] = useState<number>(1);
    const [currentFilename, setCurrentFilename] = useState<string>("");
    const [pagesImageB64, setPagesImageB64] = useState<{ [key: number]: string }>({});

    const lang = localStorage.getItem("selectedLang") || "en";
    useEffect(() => {
        dayjs.locale(lang.startsWith("fr") ? "fr" : lang.startsWith("es") ? "es" : "en");
    }, [lang]);

    const { user, loadingUser } = useUser();
    const { logHistory } = useHistoryLogger();
    const navigate = useNavigate();

    // Fetch document data
    useEffect(() => {
        if (loadingUser || !documentId) return;

        logHistory({
            module: 'verifier',
            submodule: 'viewer',
            desc: t('HISTORY.viewer', { documentId: documentId })
        }).then();

        const fetchDocumentData = async () => {
            try {
                get(`verifier/documents/${ documentId }`, {}).then((response) => {
                    setDocumentData(response);
                    setTmpDocumentData(response);
                    setCurrentFilename(response.full_jpg_filename);
                    setPagesList([...Array(response.nb_pages).keys()].map(i => i + 1));
                    setDocumentDataLoading(false);
                    setReadOnly(!['WAIT_THIRD_PARTY', 'NEW'].includes(response.status));
                });
                if (user && user.id) {
                    updateDocument({ locked: true, locked_by: user.id }).then();
                }
            } catch (error) {
                console.error("Error fetching document data :", error);
            }
        };
        fetchDocumentData().then();
    }, [documentId, loadingUser]);

    // Fetch form settings
    // Fetch accounting plan
    // Fetch enable attachments config
    useEffect(() => {
        if (!documentData) return;

        const fetchEnableAttachments = async () => {
            try {
                const res = await get('config/getConfigurationNoAuth/enableAttachments');
                if (res && res.configuration) {
                    setEnableAttachments(res.configuration[0].data.value);
                }
            } catch (error) {
                console.error("Error fetching enable attachments config :", error);
            }
        };

        const fetchForm = async () => {
            try {
                const res = await get(`/forms/verifier/getById/${ documentData.form_id }`);
                if (res) {
                    setCurrentForm(res);
                    for (const output of res.outputs) {
                        const o = await get(`/outputs/verifier/getById/${ output }`);
                        setOutputs((prev: any) => [...prev, o]);
                    }
                    setLoadingOutputs(false);
                }
            } catch (error) {
                console.error("Error fetching form settings :", error);
            } finally {
                setLoadingLinksMEM(false);
            }
        };

        const fetchAccountingPlan = async () => {
            try {
                let res;
                if (documentData.customer_id && documentData.customer_id !== 0) {
                    res = await get(`/accounts/customers/getAccountingPlan/${ documentData.customer_id }`);
                } else {
                    res = await get('/accounts/customers/getDefaultAccountingPlan');
                }
                if (res && res.length > 0) {
                    setAccountingPlan(res);
                }
            } catch (error) {
                console.error("Error fetching accounting plan :", error);
            }
        };

        const fetchWorkflowDetails = async () => {
            try {
                if (documentData.workflow_id) {
                    const response = await get(`/workflows/verifier/getById/${ documentData.workflow_id }`);
                    if (response) {
                        setCurrentWorkflow(response);
                    }
                }
            } catch (error) {
                console.error('Error fetching workflow details :', error);
            }
        };

        fetchForm().then();
        fetchAccountingPlan().then();
        fetchWorkflowDetails().then();
        fetchEnableAttachments().then();
    }, [documentDataLoading]);

    // Retrieve all third parties for autocomplete
    useEffect(() => {
        const fetchAllSuppliers = async () => {
            try {
                get(`accounts/suppliers/list`).then((response) => {
                    setAllSuppliers(response.suppliers || []);
                    setSuggestionsSuppliers(response.suppliers.slice(0, 100) || []);
                });
            } catch (error) {
                console.error("Error fetching all third parties :", error);
            }
        };

        fetchAllSuppliers().then();
    }, []);

    async function fetchThirdParty(supplierId?: number) {
        try {
            const idToUse = supplierId ? supplierId : documentData.supplier_id;

            const response = await get(`accounts/suppliers/getById/${ idToUse }?full=false`);
            if (!response) return;

            let addressResponse: any = {};
            if (response.address_id) {
                addressResponse = await get(`accounts/getAdressById/${ response.address_id }`);
                delete addressResponse.id;
            }

            const supplierFull = {
                ...response,
                ...addressResponse
            };

            setCurrentSupplier(supplierFull);
            setOriginalCurrentSupplier(supplierFull);

            Object.keys(supplierFull).forEach((data: any) => {
                if (data != "id" && supplierFull[data] && (supplierId || (!tmpDocumentData?.datas?.[data] || tmpDocumentData?.datas?.[data] === ''))) {
                    updateDocumentData({ id: data }, supplierFull[data], false, true);
                    prepareDocumentData({ id: data }, supplierFull[data], supplierId);
                }
            });
            setSupplierExists(true);
        } catch (error) {
            setSupplierExists(false);
            console.error("Error fetching third party :", error);
        }
    }

    // Function to retrieve third party
    useEffect(() => {
        if (!documentData) return;
        if (!documentData.supplier_id) {
            if (documentData.datas?.name) {
                setSupplierExists(false);
            }
            setLoadingLinksMEM(false);
            return;
        }

        fetchThirdParty().then();
    }, [documentDataLoading]);

    // Function to fetch page image in base64
    useEffect(() => {
        if (!documentData) return;

        if (pagesImageB64[currentPage]) {
            return;
        }

        const fetchDocumentPages = async (page: number) => {
            try {
                const data = {
                    "type": 'full',
                    "documentId": documentId,
                    "filename": currentFilename,
                    "registerDate": documentData.register_date
                };
                post('verifier/getThumb', data).then((response) => {
                    setPagesImageB64(prev => ({ ...prev, [page]: 'data:image/jpeg;base64,' + response.file }));
                });
            } catch (error) {
                console.error(`Error fetching page ${ page } data :`, error);
            }
        };
        fetchDocumentPages(currentPage).then();
    }, [documentDataLoading, currentFilename]);

    // Create regions of ocr on fly
    useEffect(() => {
        if (!documentData || loadingCustom || loadingFormFields || formFields.length === 0) return;

        if (regionsList.length > 0 || documentData.positions.length === 0 || !fieldsZoneFilled) return;

        const supplierFields = fieldsZone.find((zone: any) => zone.id === 'supplier')?.lines;
        // If no supplier zone is setup in the form, setSupplierExists at True to avoid disabled validate button
        if (supplierFields && supplierFields?.length == 0) {
            setSupplierExists(true);
        }

        Object.keys(documentData.positions).forEach((position) => {
            let label = '';
            const pos = documentData.positions[position];
            if (!pos) return;

            if (position.includes('custom_')) {
                label = customFields.find((field) => `custom_${ field.id }` === position)?.label || position;
            } else {
                Object.keys(formFields).forEach((parent: any) => {
                    formFields[parent].forEach((line: any) => {
                        Object.values(line).filter((field: any) => typeof field !== 'boolean').forEach((field: any) => {
                            if (field.id === position) {
                                label = t(field.label);
                            }
                        });
                    });
                });
            }

            const page = documentData.pages[position] || 1;
            const newRegion = {
                id: position,
                page: page,
                x: pos.x,
                y: pos.y,
                width: pos.width,
                height: pos.height,
                label: label,
                color: '#19864B'
            };

            Object.keys(formFields).forEach((parent: any) => {
                formFields[parent].forEach((line: any) => {
                    Object.values(line).filter((field: any) => typeof field !== 'boolean').forEach((field: any) => {
                        if (field.id === position && field.color) {
                            newRegion.color = field.color;
                        }
                    });
                });
            });
            setRegionsList((prevRegions) => [...prevRegions, newRegion]);
        });
    }, [fieldsZoneFilled]);

    // Fill form
    useEffect(() => {
        if (loadingFormFields || formFields.length === 0 || fieldsZoneFilled) return;

        setFieldsZone((prevZones) => {
            const newZones = prevZones.map(zone => ({
                ...zone,
                lines: [...zone.lines],
            }));

            Object.keys(formFields).forEach((parentKey: any) => {
                const zoneIndex = newZones.findIndex(z => z.id === parentKey);
                if (zoneIndex === -1) {
                    return;
                }

                if (formFields[parentKey] !== null) {
                    formFields[parentKey].forEach((line: any) => {
                        Object.values(line).filter((field: any) => typeof field !== 'boolean').forEach((field: any) => {
                            if (field.id.includes('custom_') && !field.settings) {
                                const customField: any = customFields.find((f) => `custom_${ f.id }` === field.id);
                                if (customField) {
                                    if (field.type === 'regex') {
                                        field.type = customField.settings?.regex?.format;
                                    }
                                    field.settings = customField.settings;
                                }
                            }

                            if (field.id === 'civility') {
                                field.settings = { options: civilities };
                            }

                            if (field.default_value && (!tmpDocumentData?.datas?.[field.id] || tmpDocumentData?.datas?.[field.id] === '')) {
                                let value = field.default_value;
                                if (field.type === 'date') {
                                    if (value === 'default_today') {
                                        value = dayjs().format('YYYY-MM-DD');
                                    } else {
                                        value = dayjs(field.default_value, 'YYYY-MM-DD');
                                    }
                                }

                                updateDocumentData(field, value, true, true);
                                if (errors[field.id]) return;

                                prepareDocumentData(field, value);
                            }
                        });
                        newZones[zoneIndex].lines.push(line);
                    });
                }
            });

            // Handle duplicable lines
            newZones.forEach((zone) => {
                const duplicableLines = newZones.find(z => z.id === zone.id)?.lines.filter((line: any) => line.duplicable && !line.duplicated);
                if (duplicableLines && duplicableLines.length > 0) {
                    duplicableLines.forEach((line: any) => {
                        const lineIndex = newZones.find(z => z.id === zone.id)?.lines.indexOf(line) || -1;
                        line.duplicated = true;

                        const duplicableFields = Object.values(line).filter((field: any) => typeof field !== 'boolean');

                        let newLineAdded = false;
                        duplicableFields.forEach((field: any) => {
                            // check if documentData.datas has multiple entries for this base field using regex
                            const regex = new RegExp(`^${ field.id.replace(/_\d+$/, '') }_(\\d+)$`);
                            const matchingFields = Object.keys(tmpDocumentData?.datas || {}).filter((dataFieldId) => regex.test(dataFieldId));

                            if (matchingFields.length > 0 && !newLineAdded) {
                                const maxCpt = matchingFields.length;
                                for (let i = 1; i <= maxCpt; i++) {
                                    newLineAdded = true;
                                    handleDuplicateLine(line, zone, lineIndex, true);
                                }
                            }
                        });
                    });
                }
            });

            setFieldsZoneFilled(true);
            return newZones;
        });
    }, [formFields]);

    // Check if form has errors to disable validate button
    useEffect(() => {
        const hasError = Object.values(errors).some((error) => error !== null);
        setFormHasError(hasError);
    }, [errors]);

    // Unlock document (when leaving page)
    useEffect(() => {
        const handleBeforeUnload: () => void = async () => {
            await updateDocument({ locked: false, locked_by: null });
        };

        window.addEventListener("beforeunload", handleBeforeUnload);

        return () => {
            // When component unmounts
            updateDocument({ locked: false, locked_by: null }).then();
            window.removeEventListener("beforeunload", handleBeforeUnload);
        };
    }, []);

    // Disable fields
    useEffect(() => {
        if (!documentData) return;

        if (loadingUpdateValidate || loadingUpdateRefuse || readOnly) {
            setDisableFields(true);
        } else {
            setDisableFields(false);
        }
    }, [loadingUpdateValidate, loadingUpdateRefuse, documentData]);

    // Setup links if export_mem outputs
    useEffect(() => {
        if (loadingOutputs) return;
        if (!currentSupplier) return;
        if (!outputs || outputs.length === 0) return;

        const setupLinksMEM = async () => {
            for (const o of outputs) {
                if (o.output_type_id === 'export_mem' && o.data?.options?.links) {
                    const enabled = o.data.options.links.find((link: any) => link.id === 'enabled').value;
                    if (enabled) {
                        const data: any = {
                            "host": o.data.options.auth[0].value,
                            "login": o.data.options.auth[1].value,
                            "password": o.data.options.auth[2].value,
                            "supplierCustomId": currentSupplier?.vat_number + currentSupplier?.siret
                        };

                        o.data.options?.links.forEach((elem: any) => {
                            if (elem.id && elem.value) {
                                data[elem.id] = elem.value;
                            }
                        });

                        const res = await post('/mem/getDocumentsWithContact', data);
                        if (res && res.count >= 1) {
                            fieldsZone.forEach((zone) => {
                                zone.lines.forEach((line: any) => {
                                    Object.values(line).filter((field: any) => typeof field !== 'boolean').forEach((field: any) => {
                                        if (field.id === data['openCaptureField']) {
                                            field.type = 'autocomplete';
                                            field.values = res.resources.map((doc: any) => ({
                                                id: doc.res_id,
                                                value: doc.res_id,
                                                label: doc.data,
                                                extras: [doc.alt_identifier]
                                            }));
                                        }
                                    });
                                });
                            });
                        }
                    }
                }
            }
            setLoadingLinksMEM(false);
        };

        setupLinksMEM().then();
    }, [outputs, currentSupplier]);

    const handlePrev = () => {
        if (currentPage > 1) {
            changePage(currentPage - 1);
        }
    };

    const handleNext = () => {
        if (currentPage < totalPages) {
            changePage(currentPage + 1);
        }
    };

    const changePage = (page: number) => {
        const extension = currentFilename.split('.').pop();
        const oldCpt = String(currentPage).padStart(3, '0');
        const newCpt = String(page).padStart(3, '0');
        const newFilename = currentFilename.replace(`-${ oldCpt }.${ extension }`, `-${ newCpt }.${ extension }`);
        setCurrentPage(page);
        setCurrentFilename(newFilename);
    };

    const handleDownloadOriginalFile = () => {
        if (!documentData) return;

        const fetchAndDownload = async () => {
            try {
                post(`verifier/getOriginalFile/${ documentId }`, {}).then((response) => {
                    const link = document.createElement('a');
                    link.href = `data:${ response.mime };base64,` + response.file;
                    link.download = documentData.original_filename;
                    document.body.appendChild(link);
                    link.click();
                    document.body.removeChild(link);
                });
            } catch (error) {
                console.error("Error downloading original file:", error);
            }
        };
        fetchAndDownload().then();
    };

    const handleChangeIndicatorsVisible = () => {
        setIndicatorsVisible(!indicatorsVisible);
        const annotations = document.querySelectorAll('.annotation');
        annotations.forEach((annotation) => {
            if (indicatorsVisible) {
                annotation.classList.add('hidden!');
            } else {
                annotation.classList.remove('hidden!');
            }
        });
    };

    const handleFocusField = (id: string, label: string, color: string) => {
        setFocusedField({ 'id': id, 'label': label, 'color': color });
    };

    const handleEnd = async (activeRegion: string, regions: Region[]) => {
        setFocusedField(null);

        if (activeRegion) {
            const region = regions.find(region => region.id === activeRegion);
            const bddRegion = regionsList.find(region => region.id === activeRegion);

            if (!region) return;
            // Check if region is similar to bddRegion
            // If yes, do not launch ocr on fly
            if (region && bddRegion) {
                const delta = 20; // pixels
                if (Math.abs(region.x - bddRegion.x) < delta &&
                    Math.abs(region.y - bddRegion.y) < delta &&
                    Math.abs(region.width - bddRegion.width) < delta &&
                    Math.abs(region.height - bddRegion.height) < delta) {
                    return;
                }
            }

            await ocrOnFly(activeRegion, region);
        }
    };

    const handleDelete = async (activeRegion: string) => {
        if (!activeRegion) return;

        delete documentData.datas[activeRegion];
        delete documentData.pages[activeRegion];
        delete documentData.positions[activeRegion];
        try {
            await put('/verifier/documents/' + documentId + '/deleteData', { 'fieldId': activeRegion });
            await put('/verifier/documents/' + documentId + '/deletePage', { 'fieldId': activeRegion });
            await put('/verifier/documents/' + documentId + '/deletePosition', { 'fieldId': activeRegion });

            showToast(t('VERIFIER.delete_field_success'), 'success');
        } catch (error) {
            console.error("Error deleting page data:", error);
        }
    };

    const handleDuplicateLine = (line: any, zone: any, lineIndex: number, fromInit: boolean = false) => {
        if (disableFields) return;

        const fields = Object.values(line).filter((field: any) => typeof field !== 'boolean');
        setFieldsZone((prevZones) => {
            const newZones = prevZones.map(z => ({
                ...z,
                lines: [...z.lines],
            }));

            const zoneIndex = newZones.findIndex(z => z.id === zone.id);
            if (zoneIndex === -1) {
                return prevZones;
            }

            const newLine: any = {};
            fields.forEach((field: any, index: number) => {
                const cpt = newZones[zoneIndex].lines.reduce((acc, curr) => {
                    const lineFields = Object.values(curr).filter((f: any) => typeof f !== 'boolean');
                    lineFields.forEach((f: any) => {
                        if (f.id.startsWith(field.id.replace(/_\d+$/, ''))) {
                            acc++;
                        }
                    });
                    return acc;
                }, 0);

                const fieldCpt = field.id.split('_')[field.id.split('_').length - 1];
                let fieldWithoutCpt = field.id;
                let labelWithoutCpt = t(field.label);
                if (!isNaN(parseInt(fieldCpt))) {
                    fieldWithoutCpt = field.id.replace(`_${ fieldCpt }`, '');
                    labelWithoutCpt = field.label.replace(` ${ fieldCpt }`, '');
                }
                newLine[index] = {
                    ...field,
                    value: '',
                    id: `${ fieldWithoutCpt }_${ cpt }`,
                    label: labelWithoutCpt + ` ${ cpt }`
                };
            });

            formFields[zone.id.replace('zone-')].push(newLine);

            const insertIndex = lineIndex !== -1 ? lineIndex + 1 : newZones[zoneIndex].lines.length;

            newZones[zoneIndex].lines.splice(insertIndex, 0, newLine);
            return newZones;
        });

        if (!fromInit) {
            setUnSavedChanges(true);
        }
    };

    // Function to update document data (only array, not on database) and validate fields
    const updateDocumentData = (field: any, value: any, checkSupplier: boolean = true, fromInit: boolean = false) => {
        // Autocomplete fields resolve to a MEM resource : store the chrono (label) as the field's value,
        // but keep the res_id alongside so it can be sent to export_mem for linking
        let resId: any = undefined;
        if (field.type === 'autocomplete') {
            const selected = (typeof value === 'object' && value !== null)
                ? value
                : field.values?.find((item: any) => item.value === value);
            resId = selected ? selected.value : null;
            value = selected ? selected.label : value;
        }

        field.error = errorCheck(field, value);
        setErrors((prevErrors) => ({
            ...prevErrors,
            [field.id]: field.error
        }));

        setTmpDocumentData((prevData: any) => ({
            ...prevData,
            datas: {
                ...prevData.datas,
                [field.id]: value,
                ...(field.type === 'autocomplete' ? { [`${ field.id }__res_id`]: resId } : {})
            }
        }));

        if (field.type === 'autocomplete' && !readOnly) {
            setDocumentData((prevData: any) => ({
                ...prevData,
                datas: {
                    ...prevData.datas,
                    [`${ field.id }__res_id`]: resId
                }
            }));
        }

        if (!fromInit && !checkIfFieldIsSupplierField(field.id)) {
            setUnSavedChanges(true);
        }

        // Detect supplier change
        let supplierExists = true;
        let supplierChange = false;
        if (checkIfFieldIsSupplierField(field.id) && value) {
            if (originalCurrentSupplier && value !== originalCurrentSupplier[field.id]) {
                supplierChange = true;
            }

            if (checkSupplier && !originalCurrentSupplier) {
                supplierExists = false;
            }
            setSupplierExists(supplierExists);
        }

        setSupplierChanged(supplierChange);
        prepareDocumentData(field, value);
    };

    function errorCheck(field: any, value: any) {
        let error: string | null = null;

        if (field.required && (!value || value.toString().trim() === '')) {
            error = t('FORMS.field_required');
        }

        if (field.type === 'date' && !error) {
            if (value) {
                const dateValue = dayjs(value, 'YYYY-MM-DD', true);
                if (!dateValue.isValid()) {
                    error = t('FORMS.invalid_date');
                }
            }
        }

        if (!error && (value && field.format)) {
            const regex = new RegExp(patterns[field.format]);
            if (!regex.test(value)) {
                error = t('FORMS.invalid_pattern');
            }
        }
        return error;
    }

    function checkIfFieldIsSupplierField(fieldId: string) {
        const supplierFields = fieldsZone.find(zone => zone.id === 'supplier')?.lines.flat();
        let fieldIsSupplierField = false;
        supplierFields?.forEach((field: any) => {
            if (Object.values(field).filter((l: any) => typeof l !== 'boolean').find((f: any) => f.id === fieldId)) {
                fieldIsSupplierField = true;
            }
        });
        return !!(supplierFields && fieldIsSupplierField);
    }

    // Function to save document data to database
    // supplierId is used when updating supplier to force database update
    const prepareDocumentData = (field: any, value: any, supplierId?: number | undefined) => {
        if (readOnly) {
            return;
        }

        if (errors[field.id]) {
            return;
        }

        if (documentData['datas'][field.id] === value) {
            return;
        }

        if (value === null || value === undefined) {
            return;
        }

        // Do not save supplier data if supplier changed and still not updated
        if (checkIfFieldIsSupplierField(field.id) && (supplierChanged || !supplierExists) && !supplierId) {
            return;
        }

        setDocumentData((prevData: any) => ({
            ...prevData,
            datas: {
                ...prevData.datas,
                [field.id]: value
            }
        }));
    };

    const saveDocumentData = async (data: any) => {
        try {
            await put(`verifier/documents/${ documentId }/updateData`, data);
        } catch (error) {
            console.error("Error saving document data:", error);
        }
    };

    async function updateDocument(data: any) {
        setLoadingUpdateDocumentData(true);
        try {
            const res = await put(`verifier/documents/${ documentId }/update`, data);
            setLoadingUpdateDocumentData(false);
            return res;
        } catch (error) {
            console.error("Error updating document:", error);
        }
    }

    const saveDocumentPosition = async (data: any) => {
        if (!data || Object.keys(data).length === 0) return;

        try {
            await put(`verifier/documents/${ documentId }/updatePosition`, data);

            if (documentData.supplier_id && currentSupplier) {
                data['form_id'] = documentData.form_id;
                await put(`accounts/supplier/${ documentData.supplier_id }/updatePosition`, data);
            }
        } catch (error) {
            console.error("Error saving document position:", error);
        }
    };

    const saveDocumentPage = async (data: any) => {
        if (!data || Object.keys(data).length === 0) return;

        try {
            await put(`verifier/documents/${ documentId }/updatePage`, data);

            if (documentData.supplier_id && currentSupplier) {
                data['form_id'] = documentData.form_id;
                await put(`accounts/supplier/${ documentData.supplier_id }/updatePage`, data);
            }
        } catch (error) {
            console.error("Error saving document page:", error);
        }
    };

    const getWidthLine = useCallback((line: any) => {
        const fields = Object.values(line).filter((f: any) => typeof f !== 'boolean');

        switch (fields.length) {
            case 1:
                return 'w-full';
            case 2:
                return 'w-1/2';
            case 3:
                return 'w-1/3';
            case 4:
                return 'w-1/4';
            default:
                return 'w-1/5';
        }
    }, []);

    function retrieveFieldById(fieldId: string) {
        let field = null;
        Object.keys(formFields).forEach((parentKey: any) => {
            formFields[parentKey].forEach((line: any) => {
                Object.values(line).filter((l: any) => typeof l !== 'boolean').forEach((lField: any) => {
                    if (lField.id === fieldId) {
                        field = lField;
                    }
                });
            });
        });

        return field;
    }

    const handleSupplierSearch = (value: string, fieldId: string) => {
        if (!value || value.trim() === '') {
            setSuggestionsSuppliers(allSuppliers.slice(0, 100));
            return;
        }
        const query = value.toLowerCase();
        const filtered = allSuppliers.filter((supplier) =>
            fieldId === 'name' ? supplier.name?.toLowerCase().includes(query) : supplier.lastname?.toLowerCase().includes(query)
        );
        setSuggestionsSuppliers(filtered.slice(0, 100));

        updateDocumentData({ id: fieldId }, value);
    };

    const handleSupplierChange = async (field: any, value: any) => {
        if (typeof value === 'object' && value !== null) {
            const newSupplier = value;
            value = value[field.id];

            await updateDocument({ 'supplier_id': newSupplier.id }).then(() => {
                documentData.supplier_id = newSupplier.id;
                fetchThirdParty().then(() => {
                    showToast(t('VERIFIER.supplier_associated_success'), 'success');
                });
            });
        }
        updateDocumentData({ id: field.id }, value);
    };

    async function ocrOnFly(fieldId: string, region: Region) {
        try {
            let lang = localStorage.getItem('backendLang') || 'fra';
            if (currentSupplier && currentSupplier.document_lang && currentSupplier.document_lang !== '') {
                lang = currentSupplier.document_lang;
            }

            const field: any = retrieveFieldById(fieldId);
            if (!field) return;

            let removeSpaces = false;
            if (fieldId.includes('custom_')) {
                const customField: any = customFields.find((field) => `custom_${ field.id }` === fieldId && field.type === 'regex');
                if (customField) {
                    if (customField.settings && customField.settings.regex) {
                        const cfSettings = customField.settings;
                        removeSpaces = cfSettings.regex.remove_spaces ? cfSettings.regex.remove_spaces : false;
                    }
                }
            }

            const data = {
                'lang': lang,
                'selection': region,
                'fileName': currentFilename,
                'removeSpaces': removeSpaces,
                'registerDate': documentData.register_date
            };
            post('verifier/ocrOnFly', data).then((response) => {
                if (!response || !response.result) {
                    return;
                }

                updateDocumentData(field, response.result);
                if (field.error) return;

                prepareDocumentData(field, response.result);

                setRegionsList((prevRegions) => {
                    const existingIndex = prevRegions.findIndex(
                        (r) => r.id === region.id
                    );

                    if (existingIndex !== -1) {
                        const updatedRegions = [...prevRegions];
                        updatedRegions[existingIndex] = region;
                        return updatedRegions;
                    }

                    return [...prevRegions, region];
                });

                setRegionsChanged(true);
            });
        } catch (error) {
            console.error("Error during OCR on fly:", error);
        }
    }

    const validateDocument = async () => {
        if (unSavedChanges) {
            await handleSaveChanges();
        }

        setLoadingUpdateValidate(true);

        // Final error check before validate
        let hasError = false;
        Object.keys(formFields).forEach((parentKey: any) => {
            formFields[parentKey].forEach((line: any) => {
                Object.values(line).filter((l: any) => typeof l !== 'boolean').forEach((field: any) => {
                    const value = tmpDocumentData?.datas?.[field.id];
                    const error = errorCheck(field, value);
                    if (error) {
                        hasError = true;
                        showToast(t('VERIFIER.correct_errors_before_validate'), 'error');
                        setErrors((prevErrors) => ({
                            ...prevErrors,
                            [field.id]: error
                        }));
                    }
                });
            });
        });

        if (hasError) {
            setLoadingUpdateValidate(false);
            return;
        }

        const countLines = {
            ['lines_count']: fieldsZone.find(z => z.id === 'lines')?.lines.length,
            ['taxes_count']: 0
        };

        fieldsZone.find(z => z.id === 'facturation')?.lines.forEach((line: any) => {
            Object.values(line).filter((f: any) => typeof f !== 'boolean').forEach((field: any) => {
                if (field.id.includes('vat_amount') || field.id.includes('vat_rate') || field.id.includes('no_rate_amount')) {
                    const cpt = parseInt(field.id.match(/\d+/g)) + 1;
                    if (cpt && cpt > (countLines['taxes_count'])) {
                        countLines['taxes_count']++;
                    }
                }
            });
        });

        saveDocumentData(countLines).then(() => {
            setDocumentData((prevData: any) => ({
                ...prevData,
                datas: {
                    ...prevData.datas,
                    ...countLines
                }
            }));
        });

        if (currentForm.outputs && currentForm.outputs.length > 0) {
            let outputError = false;
            let cpt = 0;
            for (const outputId of currentForm.outputs) {
                try {
                    const output = await get(`outputs/verifier/getById/${ outputId }`);
                    if (!output) return;

                    await post(`verifier/documents/${ documentId }/${ output.output_type_id }`, output);
                    cpt += 1;
                    showToast(t('VERIFIER.output_executed_successfully', { 'output_label': output.output_label }), 'success');

                    if (outputError) {
                        showToast(t('VERIFIER.output_error'), 'error');
                        setLoadingUpdateValidate(false);
                        return;
                    }

                    logHistory({
                        module: 'verifier',
                        submodule: 'output_executed',
                        desc: t('HISTORY.output_executed', { outputLabel: output.output_label, documentId: documentId })
                    }).then();

                    if (cpt === currentForm.outputs.length) {
                        logHistory({
                            module: 'verifier',
                            submodule: 'document_validated',
                            desc: t('HISTORY.document_validated', { documentId: documentId })
                        }).then();

                        if (currentWorkflow?.process?.delete_documents) {
                            await get('/verifier/documents/' + documentId + '/deleteDocuments');
                        }

                        await updateDocument({ 'status': 'END', 'locked': false, 'locked_by': null }).then(() => {
                            setLoadingUpdateValidate(false);
                            showToast(t('VERIFIER.document_validated'), 'success');
                            navigate('/home');
                        });
                    }
                } catch (error) {
                    cpt += 1;
                    outputError = true;
                    console.error("Error executing output on validate:", error);
                }
            }
        }
        setLoadingUpdateValidate(false);
    };

    const refuseDocument = async () => {
        if (unSavedChanges) {
            await handleSaveChanges();
        }

        setLoadingUpdateRefuse(true);
        logHistory({
            module: 'verifier',
            submodule: 'document_refused',
            desc: t('HISTORY.document_refused', { documentId: documentId })
        }).then();

        await updateDocument({ 'status': 'ERR', 'locked': false, 'locked_by': null }).then(() => {
            showToast(t('VERIFIER.document_refused'), 'success');
            setLoadingUpdateRefuse(false);
            navigate('/home');
        });
    };

    const getFilteredConditionalOptions = (field: any) => {
        if (!field.settings?.options) return [];
        if (!field.settings?.conditional) {
            return field.settings.options.map((option: any) => {
                return { ...option, value: option.id };
            });
        }

        const options: any[] = [];
        field.settings.options.forEach((option: any) => {
            const conditionalCustomField = customFields.find((f) => f.id === option.conditional_custom_field);
            if (conditionalCustomField) {
                const conditionalFieldId = 'custom_' + String(option.conditional_custom_field);
                let conditionalFieldValue = tmpDocumentData?.datas?.[conditionalFieldId];
                if (conditionalCustomField.type === 'select') {
                    const cfSettings = conditionalCustomField.settings;
                    const conditionalOption = cfSettings.options.find((o: any) => o.id === conditionalFieldValue.id);
                    if (conditionalOption) {
                        conditionalFieldValue = conditionalOption.label;
                    }
                }

                if (conditionalFieldValue === option.conditional_custom_value) {
                    options.push({
                        'value': option.id,
                        'label': option.label
                    });
                }
            }
        });
        return options;
    };

    if (documentDataLoading || loadingLinksMEM || !documentData) return <Loader/>;

    const handleSaveChanges = async () => {
        setLoadingUpdateDocumentData(true);

        if (regionsChanged && currentForm.settings.allow_learning) {
            const pageData: any = {};
            const positionData: any = {};

            for (const field in documentData.datas) {
                const region = regionsList.find(r => r.id === field);
                if (region) {
                    positionData[field] = {
                        ocr_from_user: true,
                        x: region.x,
                        y: region.y,
                        width: region.width,
                        height: region.height
                    };

                    pageData[field] = region.page;
                }
            }

            await saveDocumentPage(pageData);
            await saveDocumentPosition(positionData);
        }

        await saveDocumentData(documentData.datas);

        setUnSavedChanges(false);
        setRegionsChanged(false);
        setLoadingUpdateDocumentData(false);

        showToast(t('VERIFIER.datas_updated'), 'success');
    };

    function showAutoLogo(field: any) {
        return !!(documentData.positions[field.id] && !documentData.positions[field.id].ocr_from_user);
    }

    return (
        <div className='flex h-full overflow-hidden'>
            { showSupplierEditor && (
                <div className="fixed inset-0 z-30">
                    <div className="absolute inset-0 bg-black/60"/>
                    <div className="absolute top-0 right-0 h-full w-[80%] bg-(--bg-primary) animate-slide-in-right">
                        <SupplierEditor
                            supplierId={ currentSupplier?.id }
                            newDatas={ tmpDocumentData?.datas || {} }
                            onClose={ () => setShowSupplierEditor(false) }
                            onUpdated={ () => {
                                if (documentData.supplier_id) {
                                    fetchThirdParty(documentData.supplier_id).then();
                                    setShowSupplierEditor(false);
                                }
                            } }
                            onCreated={ (res: any) => {
                                setDocumentData((prevData: any) => ({
                                    ...prevData,
                                    'supplier_id': res.id
                                }));
                                setTmpDocumentData((prevData: any) => ({
                                    ...prevData,
                                    'supplier_id': res.id
                                }));
                                updateDocument({ 'supplier_id': res.id }).then();
                                fetchThirdParty(res.id).then();
                                setSupplierExists(true);
                                setShowSupplierEditor(false);
                            } }
                        />
                    </div>
                </div>
            ) }

            <div className={ `w-1/2 h-full flex flex-col ${ showAttachments && enableAttachments ? '' : 'hidden' }` }>
                <AttachmentsList
                    module="verifier"
                    disabled={ disableFields }
                    documentId={ documentId }
                    onAttachmentsCountChange={ setAttachmentsCount }
                    onClose={ () => setShowAttachments(false) }
                />
            </div>

            { !showAttachments && (
                <div className='w-1/2 flex flex-col gap-4 h-full min-h-0 p-6'>
                    <Button size='sm' variant="bg_white_rounded"
                            icon={ <ArrowLeft size={ 16 }/> } onClick={ () => navigate('/home') }>
                        { t('GLOBAL.back') }
                    </Button>
                    <div className='bg-(--bg-secondary) flex-1 min-h-0 flex flex-col'>
                        <div className="border border-(--border-secondary) rounded-xl flex-1 min-h-0 overflow-hidden">
                            { !pagesImageB64[currentPage] ? (
                                <div className='w-full h-full flex flex-col items-center justify-center'>
                                    <span className='text-(--text-secondary)'>
                                        { t('VERIFIER.loading_page', { currentPage: currentPage }) }
                                        <Loader/>
                                    </span>
                                </div>
                            ) : (
                                <Annotator
                                    width={ `${ zoom }%` }
                                    disabled={ disableFields }
                                    regionsList={ regionsList }
                                    currentPage={ currentPage }
                                    focusedField={ focusedField }
                                    alt={ `Page ${ currentPage }` }
                                    imageB64={ pagesImageB64[currentPage] }
                                    originalWidth={ documentData['img_width'] }
                                    onEnd={ handleEnd }
                                    onDelete={ handleDelete }
                                />
                            ) }
                        </div>
                        <div className="flex flex-wrap gap-4 mt-4 items-center">
                            { enableAttachments && (
                                <div className="flex items-center justify-center bg-(--bg-primary) p-3.5 rounded-full
                                    cursor-pointer border border-(--border-secondary) hover:border-(--border-primary)
                                    hover:text-(--color-primary) transition-colors shrink-0 relative"
                                     onClick={ () => setShowAttachments(true) }
                                     data-tooltip-id="tooltip"
                                     data-tooltip-content={ t('VERIFIER.show_attachments') }>
                                    <Paperclip size={ 18 }/>
                                    { attachmentsCount > 0 && (
                                        <div
                                            className="z-1 absolute top-0 right-0 size-3 rounded-full bg-(--color-primary)"/>
                                    ) }
                                </div>
                            ) }
                            <div className="flex items-center justify-center bg-(--bg-primary) p-3.5 rounded-full
                                    cursor-pointer border border-(--border-secondary) hover:border-(--border-primary)
                                    hover:text-(--color-primary) transition-colors shrink-0"
                                 onClick={ handleDownloadOriginalFile }
                                 data-tooltip-id="tooltip"
                                 data-tooltip-content={ t('VERIFIER.download_original_file') }>
                                <Download size={ 18 }/>
                            </div>

                            <div className="flex bg-(--bg-primary) p-3.5 rounded-full cursor-pointer border
                                    border-(--border-secondary) grow min-w-[180px]">
                                <ZoomControl zoom={ zoom } setZoom={ setZoom }/>
                            </div>

                            <div className="flex justify-center items-center gap-2 bg-(--bg-primary) p-2 rounded-full
                                    cursor-pointer border border-(--border-secondary) min-w-[160px] whitespace-nowrap">
                                <button onClick={ handlePrev }
                                        disabled={ currentPage === 1 }
                                        className={ `cursor-pointer rounded-full transition-colors p-2 hover:text-(--color-primary)
                                                    ${ currentPage === 1 ? "text-(--text-secondary) cursor-not-allowed"
                                            : "hover:bg-(--bg-secondary) text-(--text-primary)" }` }
                                >
                                    <ChevronLeft size={ 16 }/>
                                </button>

                                <span className="whitespace-nowrap">
                                    { t('VERIFIER.page') } { currentPage } / { totalPages || 1 }
                                </span>

                                <button
                                    onClick={ handleNext }
                                    disabled={ currentPage === totalPages }
                                    className={ `cursor-pointer rounded-full transition-colors p-2 hover:text-(--color-primary)
                                ${ currentPage === totalPages ? "text-(--text-secondary) cursor-not-allowed"
                                        : "hover:bg-(--bg-secondary) text-(--text-primary)" }` }>
                                    <ChevronRight size={ 16 }/>
                                </button>
                            </div>

                            <div className="flex justify-center items-center select-none gap-3 bg-(--bg-primary) p-3
                                    rounded-full cursor-pointer border border-(--border-secondary)
                                    hover:border-(--border-primary) hover:text-(--color-primary)
                                    transition-colors shrink-0"
                                 data-tooltip-id="tooltip"
                                 data-tooltip-content={ indicatorsVisible ? t('VERIFIER.hide_indicators') : t('VERIFIER.show_indicators') }
                                 onClick={ handleChangeIndicatorsVisible }>
                                { indicatorsVisible ? <Eye size={ 18 }/> : <EyeOff size={ 18 }/> }
                            </div>
                        </div>
                    </div>
                </div>
            ) }

            <div className='w-1/2 bg-(--bg-primary) p-6 h-full border-l border-(--border-secondary) overflow-auto'>
                { documentDataLoading || formFields.length === 0 ? (
                    <Loader/>
                ) : (
                    <>
                        { disableFields && readOnly && (
                            <div className='mb-6 w-full bg-(--bg-error) p-4 rounded-lg flex flex-col gap-4 border
                                            border-(--text-error)'>
                                <div className='flex items-center gap-3'>
                                    <div className='bg-(--text-error) p-2 rounded-lg'>
                                        <PenOff className="text-white" size={ 28 }/>
                                    </div>
                                    <div className='flex flex-col'>
                                        <span className='text-(--text-error) font-semibold'>
                                            { t('VERIFIER.document_non_modifiable') }
                                        </span>
                                        <span className='text-(--text-secondary)'>
                                            { t('VERIFIER.document_non_modifiable_details') }
                                        </span>
                                    </div>
                                </div>
                            </div>
                        ) }
                        <Accordion chevronPosition="left" variant="separated" multiple
                                   defaultValue={ ['supplier', 'facturation'] }>
                            { fieldsZone.filter((zone: any) => zone.lines.length > 0).map((zone) => (
                                <Accordion.Item key={ zone.id } value={ zone.id }>
                                    <div className='flex items-center'>
                                        <Accordion.Control>
                                            { zone.name }
                                        </Accordion.Control>
                                        <ActionIcon variant="transparent">
                                            { supplierChanged && currentForm.settings?.update_supplier && zone.id === 'supplier' && !readOnly && (
                                                <Edit
                                                    size={ 20 }
                                                    className='text-(--text-primary) hover:text-(--color-primary)'
                                                    data-tooltip-id="tooltip"
                                                    data-tooltip-content={ t('VERIFIER.supplier_changed') }
                                                    onClick={ (e) => {
                                                        e.preventDefault();
                                                        e.stopPropagation();
                                                        setShowSupplierEditor(true);
                                                    } }
                                                />
                                            ) }

                                            { !supplierExists && currentForm.settings?.create_supplier && zone.id === 'supplier' && !readOnly && (
                                                <SquarePlus
                                                    size={ 20 }
                                                    className='text-(--text-primary) hover:text-(--color-primary)'
                                                    data-tooltip-id="tooltip"
                                                    data-tooltip-content={ t('VERIFIER.create_supplier') }
                                                    onClick={ (e) => {
                                                        e.preventDefault();
                                                        e.stopPropagation();
                                                        setShowSupplierEditor(true);
                                                    } }
                                                />
                                            ) }
                                        </ActionIcon>
                                    </div>
                                    <Accordion.Panel>
                                        <div className='w-full p-4 space-y-4'>
                                            { zone.lines.map((line: any, index: number) => (
                                                <div key={ index } className={ `flex gap-4` }>
                                                    { Object.values(line).filter((field: any) => typeof field !== 'boolean').map((field: any) => (
                                                        <div key={ field.id }
                                                             className={ `relative min-w-1/6 ${ getWidthLine(line) }` }>

                                                            { showAutoLogo(field) && (
                                                                <div data-tooltip-id="tooltip"
                                                                     data-tooltip-content={ t("VERIFIER.data_found_auto") }
                                                                     className='absolute z-1 -top-1 -right-1 text-(--text-secondary)/60 bg-(--bg-primary)'
                                                                >
                                                                    <Zap className='size-4'/>
                                                                </div>
                                                            ) }

                                                            { field.type === 'date' && (
                                                                <ISOCalendar
                                                                    id={ field.id }
                                                                    label={ t(field.label) }
                                                                    error={ errors[field.id] }
                                                                    disabled={ disableFields }
                                                                    required={ field.required }
                                                                    value={ tmpDocumentData?.datas?.[field.id] }
                                                                    onChange={ (e) => updateDocumentData(field, e) }
                                                                    onClick={ () => handleFocusField(field.id, field.label, field.color) }
                                                                />

                                                            ) }

                                                            { field.type === 'select' && field.settings?.options && (
                                                                <Select
                                                                    id={ field.id }
                                                                    label={ t(field.label) }
                                                                    disabled={ disableFields }
                                                                    required={ field.required }
                                                                    value={ tmpDocumentData?.datas?.[field.id] }
                                                                    options={ getFilteredConditionalOptions(field) }
                                                                    onChange={ (value) => {
                                                                        updateDocumentData(field, value);
                                                                    } }
                                                                />
                                                            ) }

                                                            { field.type === 'select' && field.id.includes('accounting_plan') && (
                                                                <Select
                                                                    filter
                                                                    id={ field.id }
                                                                    label={ t(field.label) }
                                                                    disabled={ disableFields }
                                                                    required={ field.required }
                                                                    value={ tmpDocumentData?.datas?.[field.id] }
                                                                    options={ accountingPlan.map((plan: any) => ({
                                                                        value: plan.compte_num,
                                                                        label: plan.compte_lib
                                                                    })) }
                                                                    onChange={ (value) => {
                                                                        updateDocumentData(field, value);
                                                                    } }
                                                                />
                                                            ) }

                                                            { field.type === 'autocomplete' && (
                                                                <AutocompleteInput
                                                                    id={ field.id }
                                                                    optionLabel="label"
                                                                    label={ t(field.label) }
                                                                    error={ errors[field.id] }
                                                                    disabled={ disableFields }
                                                                    required={ field.required }
                                                                    suggestions={ field.values || [] }
                                                                    value={ tmpDocumentData?.datas?.[field.id] ?? "" }
                                                                    onChange={ (value) => {
                                                                        updateDocumentData(field, value);
                                                                    } }
                                                                    search={ () => {
                                                                    } }
                                                                />
                                                            ) }

                                                            { field.type === 'text' && (
                                                                <>
                                                                    { (zone.id === 'supplier' && (field.id === 'lastname' || field.id === 'name') ? (
                                                                        <AutocompleteInput
                                                                            id={ field.id }
                                                                            label={ t(field.label) }
                                                                            optionLabel={ field.id }
                                                                            disabled={ disableFields || !currentForm.settings?.allow_supplier_autocomplete }
                                                                            error={ errors[field.id] }
                                                                            required={ field.required }
                                                                            suggestions={ suggestionsSuppliers }
                                                                            value={ tmpDocumentData?.datas?.[field.id] ?? "" }
                                                                            onChange={ (value) => {
                                                                                handleSupplierChange(field, value);
                                                                            } }
                                                                            search={ (value: string) => {
                                                                                handleSupplierSearch(value, field.id);
                                                                            } }
                                                                        />
                                                                    ) : (
                                                                        <Input
                                                                            id={ field.id }
                                                                            key={ field.id }
                                                                            type={ field.type }
                                                                            label={ t(field.label) }
                                                                            disabled={ disableFields }
                                                                            error={ errors[field.id] }
                                                                            required={ field.required }
                                                                            value={ tmpDocumentData?.datas?.[field.id] ?? "" }
                                                                            onClick={ () => handleFocusField(field.id, field.label, field.color) }
                                                                            onChange={ (e) => updateDocumentData(field, e.target.value) }
                                                                        />
                                                                    )) }
                                                                </>
                                                            ) }
                                                        </div>
                                                    )) }
                                                    { line.duplicable && (
                                                        <div data-tooltip-id="tooltip"
                                                             data-tooltip-content={ t('FORMS.duplicate_line') }
                                                             className={ `flex items-center justify-center
                                                                ${ disableFields ? 'cursor-not-allowed opacity-50' : 'cursor-pointer' }` }
                                                             onClick={ () => {
                                                                 handleDuplicateLine(line, zone, index);
                                                             } }>
                                                            <Copy size={ 18 }/>
                                                        </div>
                                                    ) }
                                                </div>
                                            )) }
                                        </div>
                                    </Accordion.Panel>
                                </Accordion.Item>
                            )) }
                        </Accordion>
                        <div className='flex mt-6 w-full items-center gap-4'>
                            <div className='flex gap-2'>
                                <Tooltip
                                    id="tooltip-outputs"
                                    render={ () => (
                                        <div className='flex flex-col gap-1'>
                                            <div className='font-semibold'>
                                                { t('GLOBAL.executed_outputs') }
                                            </div>
                                            <div className='text-(--text-secondary)'>
                                                { outputs && outputs.length > 0 ? outputs.map((o: any) => o.output_label).join(", ") : t('VERIFIER.no_outputs') }
                                            </div>
                                        </div>
                                    ) }
                                />
                                <CircleAlert data-tooltip-id="tooltip-outputs" size={ 18 } className='cursor-pointer'/>
                                <Save size={ 18 }
                                      onClick={ () => unSavedChanges && !disableFields && handleSaveChanges() }
                                      className={ `cursor-pointer ${ (!unSavedChanges || disableFields) && 'pointer-events-none cursor-not-allowed opacity-50' }` }
                                      data-tooltip-id="tooltip"
                                      data-tooltip-content={ t('GLOBAL.save_modifications') }/>
                            </div>
                            <div className='grow basis-0 w-full' { ...(supplierChanged && {
                                "data-tooltip-id": "tooltip",
                                "data-tooltip-content": t('VERIFIER.save_supplier_modification')
                            }) }>
                                <Button className='w-full' variant='danger' onClick={ () => refuseDocument() }
                                        disabled={ loadingUpdateData || supplierChanged || !supplierExists
                                            || formHasError || disableFields
                                            || !currentForm.settings?.refuse_document}>
                                    { !loadingUpdateRefuse ? t('FORMS.refuse') : t('FORMS.refuse_loading') }
                                </Button>
                            </div>
                            <div className='grow basis-0 w-full' { ...(supplierChanged && {
                                "data-tooltip-id": "tooltip",
                                "data-tooltip-content": t('VERIFIER.save_supplier_modification')
                            }) }>
                                <Button className='w-full' onClick={ () => validateDocument() }
                                        disabled={ loadingUpdateData || supplierChanged || (!supplierExists)
                                            || formHasError || disableFields
                                            || !currentForm.settings?.validate_document }>
                                    { loadingUpdateValidate && !formHasError ? t('FORMS.validate_loading') : t('FORMS.validate') }
                                </Button>
                            </div>
                        </div>
                    </>
                ) }
            </div>
        </div>
    );
}
