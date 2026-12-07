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

import { t } from "i18next";
import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { CloudUpload, Package } from "lucide-react";

import { Select } from "./Select";
import { hasRequiredPermissions } from "./auth/auth";

import { useUser } from "../services/hooks/useUser";
import { useCustom } from "../services/custom/customContext";

export default function TopBar() {
    const custom = useCustom();
    const location = useLocation();

    const options = [
        {
            id: 'verifier',
            privilege: 'access_verifier',
            label: t('ONBOARD.verifier'),
            img: '/imgs/Open-Capture_Verifier.svg'
        },
        {
            id: 'splitter',
            privilege: 'access_splitter',
            label: t('ONBOARD.splitter'),
            img: '/imgs/Open-Capture_Splitter.svg'
        }
    ];

    const { user, loadingUser } = useUser();
    const [selected, setSelected] = useState<string | null>(null);

    const handleSelect = (option: string) => {
        setSelected(option);
        localStorage.setItem(`${ custom }_selectedModule`, option);
        window.dispatchEvent(new Event("updateModule"));
    };

    const storedModule = localStorage.getItem(`${ custom }_selectedModule`);
    if (storedModule && !selected) {
        handleSelect(storedModule);
    }

    if (!storedModule) {
        handleSelect('verifier');
    }

    if (loadingUser) return;

    const selectedOption = options.find(o => o.id === selected);
    const moduleOptions = options.map((option) => ({
        img: option.img,
        value: option.id,
        label: option.label,
        disabled: !hasRequiredPermissions(user, [option.privilege])
    }));

    const standardClasses = "flex items-center rounded-lg p-2.5 gap-2 hover:text-(--color-primary) text-(--text-secondary) font-semibold transition-colors border border-transparent";
    const activeClasses = "bg-(--bg-selected) text-(--color-primary)! hover:text-(--color-primary)! border-(--border-primary)!";

    return (
        <header
            className="w-full flex shrink-0 items-center justify-between px-6 py-4 bg-(--bg-primary) border-b border-(--border-secondary)">
            <div className="flex items-center gap-4">
                <Select
                    id="module-TopBar"
                    searchable={ false }
                    value={ selected || '' }
                    className="module-TopBar"
                    options={ moduleOptions }
                    onChange={ (value) => value && handleSelect(value) }
                    leftSection={ selectedOption && (
                        <img src={ selectedOption.img } alt="" className="object-contain select-none"/>
                    ) }
                    renderOption={ ({ option }: { option: any }) => (
                        <div className="flex items-center gap-2">
                            <img src={ option.img } alt={ option.label } className="size-8 object-contain select-none"/>
                            <span>{ option.label }</span>
                        </div>
                    ) }
                />

                <Link
                    to="/home"
                    className={ `${ standardClasses } ${ location.pathname.includes('/home') && activeClasses }` }
                    onClick={ () => {
                        if (location.pathname == '/home') {
                            window.dispatchEvent(new Event('refreshHome'));
                        }
                    } }
                >
                    <Package size={ 24 }/>
                    { storedModule === 'verifier' ? t('VERIFIER.documents') : t('GLOBAL.batches') }
                </Link>

                { hasRequiredPermissions(user, ['upload']) && (
                    <>
                        <Link
                            to="/upload"
                            className={ `${ standardClasses } ${ location.pathname.includes('/upload') && activeClasses }` }
                        >
                            <CloudUpload size={ 24 }/>
                            { t('GLOBAL.upload') }
                        </Link>
                    </>
                ) }
            </div>
        </header>
    );
}
