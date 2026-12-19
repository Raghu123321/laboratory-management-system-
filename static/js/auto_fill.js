// ============================================================
// auto_fill.js — Separate Auto Fill for Patient Info & Each Test
// - autoFillPatientDetails(): fills ONLY upper Patient Information card
//   ("test 1", "test 2", "test 3", ...). Never touches test tabs.
// - autoFillSingleTest(analysisName): fills ONLY that specific test tab
//   with complete, realistic values (ALL 33 microbiology antibiotics,
//   ALL template fields, custom fields & comment). Never touches patient info.
// ============================================================

let autoFillCounter = null;
const perTestFillCount = {};

function _rand(min, max, decimals = 0) {
    const val = min + Math.random() * (max - min);
    return decimals > 0 ? val.toFixed(decimals) : String(Math.round(val));
}

function _pick(arr) {
    return arr[Math.floor(Math.random() * arr.length)];
}

function _maybeAbnormal(normalRange, lowRange, highRange, decimals = 1, chance = 0.25) {
    const r = Math.random();
    if (r < chance / 2 && lowRange) return _rand(lowRange[0], lowRange[1], decimals);
    if (r < chance && highRange) return _rand(highRange[0], highRange[1], decimals);
    return _rand(normalRange[0], normalRange[1], decimals);
}

// All 33 microbiology antibiotic field names (matches services/template_service.py)
const ALL_MICRO_ANTIBIOTICS = [
    'penicillin_g', 'ampicillin', 'amoxycillin', 'cloxacillin', 'piperacillin',
    'erythromycin', 'clindamycin', 'cephalexin', 'cefuroxime', 'cefotaxime',
    'ceftazidim', 'aztreofloxacin', 'aztreonam', 'ceftriaxone', 'cephazolin',
    'amikacin', 'ofloxacin', 'augmantin', 'gentamicin', 'tetracycline',
    'chloramphenicol', 'septrin', 'nalidixic', 'ciprofloxacin', 'polymyxin_b',
    'neomycin', 'rifampicin', 'vancomycin', 'rovamycin', 'minocyline',
    'ceclor', 'nitro_furantion', 'doxycycline',
];

const FAKE_DATA_GENERATORS = {
    HEMATOLOGY(ctx) {
        const isMale = ctx.gender === 'Male';
        const abn = ctx.allowAbn;
        const hb = isMale
            ? _maybeAbnormal([13.2, 16.8], [10.4, 12.6], [17.3, 18.4], 1, abn ? 0.45 : 0)
            : _maybeAbnormal([12.0, 15.4], [9.6, 11.7], [15.9, 17.2], 1, abn ? 0.45 : 0);
        const rbc = isMale ? _rand(4.5, 5.8, 2) : _rand(4.0, 5.3, 2);
        const hct = _rand(isMale ? 40.5 : 37.5, isMale ? 50.8 : 46.8, 1);
        const mcv = _rand(81.0, 98.5, 1);
        const mch = _rand(27.2, 32.8, 1);
        const mchc = _rand(32.1, 35.8, 1);
        const rdw = _rand(11.6, 14.3, 1);
        const wbc = _maybeAbnormal([4.3, 10.6], [2.9, 3.8], [11.5, 14.8], 1, abn ? 0.35 : 0);

        // Differential counts summing strictly to 100.0%
        const mono = parseFloat(_rand(3.0, 9.0, 1));
        const eos = parseFloat(_rand(1.2, 5.4, 1));
        const baso = parseFloat(_rand(0.2, 0.9, 1));
        const neut = parseFloat(_rand(48.0, 68.0, 1));
        const lymph = (100.0 - neut - mono - eos - baso).toFixed(1);

        const plt = _maybeAbnormal([1.6, 4.3], [1.0, 1.4], [4.7, 5.5], 2, abn ? 0.3 : 0);
        const mpv = _rand(7.7, 11.3, 1);

        return {
            hb, rbc, hct, mcv, mch, mchc, rdw_cv: rdw, wbc,
            neutrophils: neut.toFixed(1),
            lymphocytes: lymph,
            monocytes: mono.toFixed(1),
            eosinophils: eos.toFixed(1),
            basophils: baso.toFixed(1),
            platelets: plt,
            mpv,
            _comment: 'Automated hematology analyzer verified with peripheral smear check.'
        };
    },

    CLINICAL_CHEMISTRY(ctx) {
        const abn = ctx.allowAbn;
        return {
            glucose_fasting: _maybeAbnormal([74, 99], [58, 68], [108, 152], 0, abn ? 0.35 : 0),
            glucose_2hr: _maybeAbnormal([95, 138], null, [145, 210], 0, abn ? 0.3 : 0),
            glucose_random: _rand(88, 142, 0),
            hba1c: _maybeAbnormal([4.8, 6.2], null, [6.8, 8.6], 1, abn ? 0.35 : 0),
            urea: _rand(18, 42, 0),
            creatinine: _rand(0.7, 1.2, 2),
            uric_acid: _rand(3.6, 6.8, 1),
            calcium: _rand(8.6, 10.2, 1),
            magnesium: _rand(1.7, 2.3, 2),
            phosphorus: _rand(2.6, 4.4, 1),
            cholesterol: _maybeAbnormal([135, 198], null, [215, 265], 0, abn ? 0.35 : 0),
            hdl: _rand(42, 68, 0),
            ldl: _maybeAbnormal([68, 124], null, [135, 182], 0, abn ? 0.3 : 0),
            triglycerides: _rand(72, 165, 0),
            total_protein: _rand(6.4, 8.1, 1),
            albumin: _rand(3.6, 4.9, 1),
            bilirubin_total: _rand(0.3, 1.1, 2),
            bilirubin_direct: _rand(0.1, 0.3, 2),
            alkaline_phosphatase: _rand(48, 118, 0),
            alt_agpt: _maybeAbnormal([12, 42], null, [52, 88], 0, abn ? 0.25 : 0),
            ast_agot: _rand(14, 38, 0),
            ldh: _rand(145, 240, 0),
            cpk: _rand(38, 175, 0),
            _comment: 'Fasting serum biochemistry panel analyzed under standard calibration.'
        };
    },

    HORMONES(ctx) {
        const isMale = ctx.gender === 'Male';
        return {
            total_t4: _rand(5.1, 11.4, 1),
            total_t3: _rand(0.78, 1.62, 2),
            free_t4: _rand(0.85, 1.72, 2),
            free_t3: _rand(1.65, 3.35, 2),
            tsh: _maybeAbnormal([0.75, 4.2], [0.22, 0.45], [5.4, 8.8], 2, ctx.allowAbn ? 0.3 : 0),
            prolactin: isMale ? _rand(3.2, 16.5, 1) : _rand(4.5, 21.8, 1),
            fsh: _rand(2.4, 9.2, 1),
            lh: isMale ? _rand(1.8, 9.8, 1) : _rand(2.5, 14.2, 1),
            beta_hcg: _rand(0.2, 3.1, 1),
            progesterone: isMale ? _rand(0.2, 0.9, 2) : _rand(4.8, 18.6, 1),
            total_testosterone: isMale ? _rand(3.2, 8.9, 2) : _rand(0.35, 0.85, 2),
            _comment: 'Hormone levels should be correlated with sample timing and clinical history.'
        };
    },

    TUMOR_MARKERS() {
        return {
            cea: _rand(0.6, 4.1, 2),
            psa: _rand(0.3, 3.2, 2),
            ca_15_3: _rand(4.2, 24.5, 1),
            ca_125: _rand(6.0, 29.5, 1),
            ca_19_9: _rand(5.4, 31.2, 1),
            alpha_feroprotien: _rand(1.2, 8.4, 1),
            _comment: 'Tumor markers are intended for clinical correlation and serial monitoring.'
        };
    },

    SERO_IMMU(ctx) {
        const flag = () => (ctx.allowAbn && Math.random() < 0.2 ? 'Positive' : 'Negative');
        return {
            pregnancy_test: ctx.gender === 'Female' ? _pick(['Negative', 'Negative', 'Negative', 'Positive']) : 'Negative',
            h_pylori: flag(),
            rf: _rand(2.0, 7.5, 1),
            crp: _maybeAbnormal([0.5, 5.2], null, [8.5, 24.0], 1, ctx.allowAbn ? 0.35 : 0),
            asot: _rand(40, 185, 0),
            vdrl: 'Negative',
            rw: 'Negative',
            brucella: flag(),
            proteus_ox_19: _pick(['< 1/80', '1/80', '< 1/160']),
            monospot: 'Negative',
            le_cells: 'Negative',
            widal_th: _pick(['< 1/80', '1/40', '< 1/100']),
            widal_ah: _pick(['< 1/80', '< 1/100']),
            widal_bh: _pick(['< 1/80', '< 1/100']),
            widal_to: _pick(['< 1/80', '1/40', '< 1/100']),
            widal_ao: _pick(['< 1/80', '< 1/100']),
            widal_bo: _pick(['< 1/80', '< 1/100']),
            _comment: 'Serology assay performed with positive and negative internal controls.'
        };
    },

    SERO_VIROLOGY(ctx) {
        const neg = () => (ctx.allowAbn && Math.random() < 0.15 ? 'Positive' : 'Negative');
        return {
            hbsag: 'Negative',
            hbeag: 'Negative',
            hbcigm: 'Negative',
            hbcab_total: 'Negative',
            hbeab: 'Negative',
            hbsab: _pick(['Negative', 'Positive']),
            hav_igm: 'Negative',
            hcv: 'Negative',
            hiv_1_and_2: 'Negative',
            toxoplasmosis_igm: _rand(0.15, 0.78, 2),
            toxoplasmosis_igg: _rand(2.0, 38.0, 1),
            rubella_igm: _rand(8.0, 48.0, 1),
            rubella_igg: _rand(1.2, 8.8, 1),
            cmv_igm: _rand(0.12, 0.68, 2),
            cmv_igg: _rand(0.5, 4.9, 1),
            chlamydia_igm: _rand(0.1, 0.72, 2),
            chlamydia_igg: _rand(1.0, 8.2, 1),
            chlamydia_iga: _rand(0.8, 7.6, 1),
            ebv_igm: neg(),
            ebv_igg: _pick(['Negative', 'Positive']),
            mycoplasma_igg: neg(),
            _comment: 'Virology screening performed by validated immunoassay.'
        };
    },

    URINE_ANALYSIS(ctx) {
        const mildPos = ctx.allowAbn && Math.random() < 0.3;
        return {
            color: _pick(['Pale Yellow', 'Yellow', 'Straw Yellow']),
            appearance: mildPos ? 'Slightly Turbid' : 'Clear',
            specific_gravity: _pick(['1.010', '1.015', '1.020', '1.025']),
            ph: _rand(5.2, 7.0, 1),
            glucose: mildPos ? 'Trace' : 'Negative',
            protein: mildPos ? 'Trace' : 'Negative',
            ketones: 'Negative',
            bilirubin: 'Negative',
            urobilinogen: 'Normal',
            blood: 'Negative',
            nitrite: 'Negative',
            wbc_hpf: mildPos ? '6-8' : _pick(['0-2', '1-2', '2-4']),
            rbc_hpf: _pick(['0-1', '1-2']),
            epithelial_cells_hpf: _pick(['0-2', '1-3', '2-4']),
            casts_lpf: 'Nil',
            crystals: _pick(['Nil', 'Few Calcium Oxalate', 'Nil']),
            mucous: _pick(['Nil', 'Few']),
            amorphous: _pick(['Nil', 'Few Urates']),
            bacteria: mildPos ? 'Present (+)' : 'Absent',
            yeast: 'Absent',
            parasites: 'Not Seen',
            _comment: mildPos
                ? 'Mild sediment findings noted; correlate clinically and maintain hydration.'
                : 'Routine urinalysis unremarkable.'
        };
    },

    SEMEN_ANALYSIS() {
        const a = parseInt(_rand(25, 42), 10);
        const b = parseInt(_rand(15, 28), 10);
        const c = parseInt(_rand(8, 16), 10);
        const d = Math.max(0, 100 - a - b - c);
        return {
            period: _rand(3, 5),
            volume: _rand(2.2, 4.8, 1),
            appearance: _pick(['Greyish White', 'Opalescent Grey']),
            viscosity: _pick(['Normal', 'Slightly Increased']),
            liquefaction: _rand(20, 35),
            sperm_count: _rand(28, 86),
            ph: _rand(7.3, 7.9, 1),
            rbc_hpf: _pick(['0-1', '1-2']),
            wbc_hpf: _pick(['1-2', '2-4']),
            grade_a: String(a),
            grade_b: String(b),
            grade_c: String(c),
            grade_d: String(d),
            sperm_morphology: `Normal forms: ${_rand(62, 78)}%, Head defects: ${_rand(10, 18)}%, Tail defects: ${_rand(8, 16)}%`,
            spermatocyte_hpf: _pick(['0-1', '1-2']),
            _comment: 'Analyzed within 60 minutes of collection.'
        };
    },

    STOOL_ANALYSIS(ctx) {
        const mild = ctx.allowAbn && Math.random() < 0.25;
        return {
            color: _pick(['Brown', 'Yellowish Brown', 'Dark Brown']),
            consistency: _pick(['Formed', 'Semi-formed', 'Soft']),
            ph: _rand(6.2, 7.4, 1),
            mucous: mild ? 'Present (+)' : 'Absent',
            rbcs: mild ? '2-4 /HPF' : 'Nil',
            wbcs: mild ? '4-6 /HPF' : '0-2 /HPF',
            parasites: 'No ova, cysts or trophozoites seen',
            _comment: 'Direct wet mount microscopic examination performed.'
        };
    },

    MICROBIOLOGY() {
        // Fill ALL 4 core fields AND ALL 33 antibiotics every time so no dropdown is left blank
        const result = {
            specimen: _pick(['Urine', 'Pus', 'Semen', 'Blood', 'Prostatic Secretion']),
            count: _pick(['50,000', '60,000', '70,000', '80,000', '90,000', '> 100,000']),
            gram_stain: _pick(['Positive', 'Negative']),
            organism: _pick([
                'E.scherichia coli', 'Staphylococcus aureus', 'Klebsilla species',
                'Pseudomonas species', 'Proteus species', 'Streptococcus pyogenes',
                'Staphylococcus epidermidis', 'Enterococci group'
            ]),
            _comment: 'Antibiotic susceptibility performed by Kirby-Bauer disk diffusion method (all 33 agents tested).'
        };
        const pool = ['Sensitive', 'Sensitive', 'Sensitive', 'Intermediate', 'Resistant', 'Resistant'];
        ALL_MICRO_ANTIBIOTICS.forEach(ab => {
            result[ab] = _pick(pool);
        });
        return result;
    },

    LAP_REPORT(ctx) {
        const patLabel = ctx.name ? `${ctx.name} (${ctx.age || '—'} yrs, ${ctx.gender || '—'})` : 'the patient';
        const reports = [
            {
                title: 'General Clinical Evaluation Report',
                content: `Patient ${patLabel} underwent routine laboratory screening.\n\nFindings:\n- Specimen quality verified as acceptable.\n- Observed parameters are consistent with routine screening profiles.\n- No urgent critical abnormalities flagged during initial review.\n\nImpression:\nCorrelate clinically with patient symptoms and previous records.`
            },
            {
                title: 'Follow-Up Diagnostic Summary',
                content: `Follow-up assessment performed for ${patLabel}.\n\nObservations:\n- Sample processed under standard internal quality control.\n- Key screening indices remain stable compared to baseline expectations.\n- Continued hydration, balanced diet, and routine checkup recommended.`
            },
            {
                title: 'Microscopic Screening Report',
                content: `Detailed laboratory screening note for ${patLabel}.\n\nSummary:\n- Morphology and background cellular elements appear unremarkable.\n- No atypical findings observed on examined fields.\n- Recommend physician follow-up if symptoms persist.`
            }
        ];
        return reports[(ctx.num - 1) % reports.length];
    },
};

const GENERAL_FAKE_PANELS = [
    {
        name: 'Vitamin Profile',
        rows: [
            ['Vitamin D (25-OH)', [22, 68], 'ng/mL', '30 - 100', 1],
            ['Vitamin B12', [195, 760], 'pg/mL', '200 - 900', 0],
            ['Folate (Folic Acid)', [4.5, 18.2], 'ng/mL', '3.1 - 20.5', 1],
            ['Iron', [58, 158], 'ug/dL', '60 - 170', 0],
        ],
        comment: 'Nutritional vitamin panel analyzed on fasting serum specimen.'
    },
    {
        name: 'Electrolyte Panel',
        rows: [
            ['Sodium (Na+)', [135, 146], 'mEq/L', '136 - 145', 0],
            ['Potassium (K+)', [3.5, 5.2], 'mEq/L', '3.5 - 5.1', 2],
            ['Chloride (Cl-)', [97, 108], 'mEq/L', '98 - 107', 0],
            ['Bicarbonate (HCO3-)', [22, 29], 'mEq/L', '22 - 29', 1],
        ],
        comment: 'Serum electrolytes measured via ion-selective electrode method.'
    },
    {
        name: 'Iron Studies',
        rows: [
            ['Serum Iron', [55, 165], 'ug/dL', '60 - 170', 0],
            ['Ferritin', [24, 245], 'ng/mL', '30 - 400', 1],
            ['TIBC', [255, 395], 'ug/dL', '250 - 400', 0],
            ['Transferrin Sat.', [19, 44], '%', '20 - 50', 1],
        ],
        comment: 'Correlate ferritin levels with inflammatory markers if needed.'
    },
    {
        name: 'Cardiac Screening Panel',
        rows: [
            ['Troponin I', [0.005, 0.035], 'ng/mL', '< 0.04', 3],
            ['CK-MB', [1.0, 4.8], 'ng/mL', '0 - 5.0', 1],
            ['hs-CRP', [0.3, 3.6], 'mg/L', '< 3.0', 2],
            ['NT-proBNP', [18, 118], 'pg/mL', '< 125', 0],
        ],
        comment: 'Cardiac biomarker screening; correlate with ECG and symptoms.'
    },
];

function _generateFallbackValue(inputEl, rangeStr) {
    if (inputEl.tagName === 'SELECT') {
        const opts = Array.from(inputEl.options).filter(o => o.value);
        return opts.length ? _pick(opts).value : '';
    }
    const rng = String(rangeStr || '').replace(/[–—]/g, '-').replace(/,/g, '');
    const mBand = rng.match(/([-+]?\d*\.?\d+)\s*(?:-|to)\s*([-+]?\d*\.?\d+)/i);
    if (mBand) {
        const lo = parseFloat(mBand[1]);
        const hi = parseFloat(mBand[2]);
        const dec = (mBand[1].includes('.') || mBand[2].includes('.')) ? 1 : 0;
        return _rand(lo, hi, dec);
    }
    const mLt = rng.match(/<\s*=?\s*([-+]?\d*\.?\d+)/);
    if (mLt) {
        const lim = parseFloat(mLt[1]);
        const dec = mLt[1].includes('.') ? 1 : 0;
        return _rand(Math.max(0.1, lim * 0.2), lim * 0.9, dec);
    }
    const mGt = rng.match(/>\s*=?\s*([-+]?\d*\.?\d+)/);
    if (mGt) {
        const lim = parseFloat(mGt[1]);
        const dec = mGt[1].includes('.') ? 1 : 0;
        return _rand(lim * 1.1, lim * 1.8, dec);
    }
    if (/negative|absent|nil/i.test(rng)) return 'Negative';
    return _rand(10, 95, 1);
}

function _fillGeneralTab(num) {
    const panel = GENERAL_FAKE_PANELS[(num - 1) % GENERAL_FAKE_PANELS.length];
    const customName = document.querySelector('[name="GENERAL_custom_name"]');
    if (customName) customName.value = panel.name;

    const container = document.getElementById('general-fields-container');
    if (!container) return;

    container.querySelectorAll('.general-field-row').forEach(r => r.remove());
    generalFieldCounter = 0;

    panel.rows.forEach(([fname, [lo, hi], unit, range, dec], idx) => {
        const rowNum = idx + 1;
        generalFieldCounter = rowNum;
        const newRow = document.createElement('div');
        newRow.className = 'general-field-row';
        newRow.setAttribute('data-row', rowNum);
        newRow.innerHTML = `
            <input type="text" name="GENERAL_field_name_${rowNum}" placeholder="Field Name" class="general-field-name" value="${escapeHtml(fname)}">
            <input type="text" name="GENERAL_field_value_${rowNum}" placeholder="Value" class="general-field-value" value="${escapeHtml(_rand(lo, hi, dec))}">
            <input type="text" name="GENERAL_field_unit_${rowNum}" placeholder="Unit" class="general-field-unit" value="${escapeHtml(unit)}">
            <input type="text" name="GENERAL_field_range_${rowNum}" placeholder="Normal Range" class="general-field-range" value="${escapeHtml(range)}">
            <button type="button" class="remove-field-btn" onclick="removeGeneralField(${rowNum})">❌</button>
        `;
        container.appendChild(newRow);
    });
    updateRemoveButtons();

    const commentBox = document.querySelector('[name="GENERAL_lab_comment"]');
    if (commentBox) commentBox.value = panel.comment;
}

function _showAutoFillToast(message) {
    let toast = document.getElementById('autoFillToast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'autoFillToast';
        toast.className = 'auto-fill-toast';
        document.body.appendChild(toast);
    }
    toast.textContent = message;
    toast.classList.add('show');
    clearTimeout(toast._hideTimer);
    toast._hideTimer = setTimeout(() => toast.classList.remove('show'), 2600);
}

// ============================================================
// 1. UPPER PATIENT DETAILS ONLY — never touches test results!
// ============================================================
async function autoFillPatientDetails() {
    if (autoFillCounter === null) {
        try {
            const resp = await fetch('/next-test-number');
            const data = await resp.json();
            autoFillCounter = data.next_number || 1;
        } catch (e) {
            autoFillCounter = 1;
        }
    }
    const num = autoFillCounter++;

    // Clear any previously linked existing patient
    const existingInput = document.getElementById('existingPatientId');
    if (existingInput) existingInput.value = '';
    const msg = document.getElementById('selectedPatientMsg');
    if (msg) msg.style.display = 'none';
    const clearBtn = document.getElementById('clearPatientBtn');
    if (clearBtn) clearBtn.style.display = 'none';
    const searchInput = document.getElementById('patientSearchInput');
    if (searchInput) searchInput.value = '';
    const searchResults = document.getElementById('searchResults');
    if (searchResults) searchResults.style.display = 'none';

    const name = `test ${num}`;
    const age = _rand(18, 68);
    const gender = num % 2 === 1 ? 'Male' : 'Female';
    const idNumber = `TST-${String(num).padStart(4, '0')}`;
    const phone = `98${String(10000000 + ((num * 7919) % 89999999)).padStart(8, '0').slice(0, 8)}`;

    document.querySelector('[name="name"]').value = name;
    document.querySelector('[name="patient_id_number"]').value = idNumber;
    document.querySelector('[name="phone"]').value = phone;
    document.querySelector('[name="age"]').value = age;
    document.querySelector('[name="gender"]').value = gender;

    const doctorSelect = document.querySelector('[name="doctor_name"]');
    if (doctorSelect) {
        const docs = Array.from(doctorSelect.options).filter(o => o.value);
        if (docs.length > 0) {
            doctorSelect.value = docs[(num - 1) % docs.length].value;
        }
    }

    const sampleDate = document.getElementById('sample_date');
    if (sampleDate) {
        sampleDate.value = new Date().toISOString().split('T')[0];
    }

    // Update dropdown normal ranges only (never alters entered test results!)
    if (typeof autoFillRanges === 'function') {
        autoFillRanges(true);
    }
    if (typeof resetTimer === 'function') {
        resetTimer();
    }
    _showAutoFillToast(`Filled patient details: "${name}"`);
}

// ============================================================
// 2. SINGLE TEST REPORT ONLY — never touches patient details or other tabs!
// ============================================================
function autoFillSingleTest(analysisName) {
    const pane = document.getElementById(`tab-${analysisName}`);
    if (!pane) return;

    perTestFillCount[analysisName] = (perTestFillCount[analysisName] || 0) + 1;
    const clickNum = perTestFillCount[analysisName];

    // Read current patient context WITHOUT modifying it
    const curName = document.querySelector('[name="name"]')?.value?.trim() || '';
    const curAge = parseInt(document.querySelector('[name="age"]')?.value, 10) || 28;
    const curGender = document.querySelector('[name="gender"]')?.value || 'Male';

    const ctx = {
        num: clickNum,
        name: curName,
        age: curAge,
        gender: curGender,
        allowAbn: clickNum % 2 === 0, // Alternate normal & mild abnormal for easy testing
    };

    if (analysisName === 'GENERAL') {
        _fillGeneralTab(clickNum);
        if (typeof resetTimer === 'function') resetTimer();
        _showAutoFillToast('Filled General Report with sample data');
        return;
    }

    const gen = FAKE_DATA_GENERATORS[analysisName];
    const generated = gen ? gen(ctx) : {};

    const fields = (typeof templates !== 'undefined' && templates[analysisName]) ? templates[analysisName] : [];
    let filledCount = 0;

    fields.forEach(field => {
        const inputName = `${analysisName}_${field.name}`;
        const el = pane.querySelector(`[name="${CSS.escape(inputName)}"]`);
        if (!el) return;

        let val = generated[field.name];
        if (val === undefined) {
            const rngEl = pane.querySelector(`[name="${CSS.escape(inputName + '_range')}"]`);
            const rngVal = rngEl ? rngEl.value : (field.normal_range || '');
            val = _generateFallbackValue(el, rngVal);
        }

        if (el.tagName === 'SELECT') {
            let match = Array.from(el.options).find(o => o.value === String(val));
            if (!match && val !== '') {
                match = Array.from(el.options).find(o => o.value.toLowerCase() === String(val).toLowerCase());
            }
            if (!match) {
                const validOpts = Array.from(el.options).filter(o => o.value);
                match = validOpts.length ? _pick(validOpts) : null;
            }
            el.value = match ? match.value : '';
        } else {
            el.value = val;
        }
        filledCount++;
    });

    // Also fill any user-added custom field rows in this tab
    pane.querySelectorAll('.custom-field-row').forEach(row => {
        const fnum = row.getAttribute('data-field-num');
        const nameEl = row.querySelector(`[name="${analysisName}_custom_name_${fnum}"]`);
        const valEl = row.querySelector(`[name="${analysisName}_custom_value_${fnum}"]`);
        const unitEl = row.querySelector(`[name="${analysisName}_custom_unit_${fnum}"]`);
        const rngEl = row.querySelector(`[name="${analysisName}_custom_range_${fnum}"]`);
        if (nameEl && !nameEl.value) nameEl.value = `Extra Marker ${fnum}`;
        if (rngEl && !rngEl.value) rngEl.value = '10 - 100';
        if (unitEl && !unitEl.value) unitEl.value = 'U/L';
        if (valEl && !valEl.value) valEl.value = _generateFallbackValue(valEl, rngEl ? rngEl.value : '10 - 100');
    });

    const commentBox = pane.querySelector(`[name="${CSS.escape(analysisName + '_lab_comment')}"]`);
    if (commentBox) {
        commentBox.value = generated._comment || `${analysisName.replace(/_/g, ' ')} sample results generated.`;
    }

    if (typeof resetTimer === 'function') resetTimer();
    const label = (typeof ANALYSIS_DISPLAY_NAMES !== 'undefined' && ANALYSIS_DISPLAY_NAMES[analysisName])
        ? ANALYSIS_DISPLAY_NAMES[analysisName]
        : analysisName;
    _showAutoFillToast(`Filled ${label} (${filledCount} fields)`);
}
