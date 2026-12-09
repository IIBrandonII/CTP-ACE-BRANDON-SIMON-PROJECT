const $ = s => document.querySelector(s), main = $('#main'), dialog = $('#drawer');
const esc = x => String(x ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const displayText = value => String(value ?? '').replace(/[\u2013\u2014]/g, '-');
const displayEsc = value => esc(displayText(value));
const metrics = [
    'Child pedestrian safety',
    'School violence & bullying',
    'Cafeteria health & sanitation',
    'General traffic safety',
    'Environmental conditions',
    'Perceived school safety'
], weights = [25, 20, 20, 15, 10, 10];
const metricDescriptions = [
    'Reported child pedestrian injuries and fatalities near a school; age and collision linkage must be verified.',
    'Reported school incidents and bullying; enrollment, definitions and reporting practices must be reviewed.',
    'Cafeteria inspection evidence; shared facilities and repeat inspection records require reconciliation.',
    'Reported traffic collisions near schools; counts are not adjusted for pedestrian or vehicle exposure.',
    'Area-level environmental indicators such as air quality; these do not measure a student’s individual exposure.',
    'Responses to school safety survey questions; compare only compatible survey instruments and populations.'
];
const programs = [
    'Computer science',
    'Scratch',
    'Python',
    'Robotics',
    'LEGO robotics',
    'Engineering design',
    'Science lab',
    'Environmental science',
    'Advanced mathematics',
    'Algebra I',
    'Game development',
    'STEM club',
    'Science fair',
    'After-school STEM'
];
const bands = [
    [85, '#19623c', '85-100 higher relative index'],
    [70, '#39793e', '70-<85 higher relative index'],
    [55, '#836600', '55-<70 middle relative index'],
    [40, '#a34b12', '40-<55 lower relative index'],
    [0, '#b22730', '0-<40 lower relative index']
];
const color = v => !Number.isFinite(v) || v < 0 || v > 100 ? '#666' : (bands.find(b => v >= b[0])?.[1] || '#555');
const val = v => v == null ? 'N/A' : esc(v);
const grade = v => v === 0 ? 'K' : String(v);
const range = s => displayEsc(s.grade_label || `${grade(s.grade_min)}-${grade(s.grade_max)}`);
let homeStemFocus = false;
let catalogTotal = 0;
let mode = 'unknown', chosen = [], filters = {}, all = [], geo = null, zoom = 1, pan = [0, 0], showBuffers = false, epoch = 0;
let timer, detailEpoch = 0, requestEpoch = 0, previousPage = 'home';
// Continuous page photography; the existing four assignments are authoritative.
const pageScenes = Object.freeze({home:'/assets/landing-home.webp',map:'/assets/landing-map.webp',compare:'/assets/landing-compare.webp',method:'/assets/landing-method.webp'});
const routes = ['home', 'map', 'compare', 'method'];
// Request the current photograph; embedded test images do not need a version parameter.
const comparisonPhoto = '/assets/comparison-family.jpg';
const comparisonPhotoURL = comparisonPhoto.startsWith('data:') ? comparisonPhoto : comparisonPhoto + '?v=compare-hd-5';
const realMode = () => mode === 'research' || mode === 'evidence';
let layerRequest = null;
let mapLayer = '', mapMeasure = '', mapRecords = [], relatedRecords = [], zipGeometry = null, layerGeometry = null, layerEpoch = 0, addressCandidates = [], activeOrigin = null;
const mapMeasures = {
    research: 'Research index (local only)',
    incidents: 'Reported incident categories per 100 enrolled (2024-25)',
    traffic: 'Crashes within 200 m (2023-25)',
    child: 'Injured/killed pedestrians under 18 (200 m, 2023-25)',
    cafeteria: 'Coded violations per latest permit visit (shared lot)',
    air: 'PM2.5 community district (2024, µg/m³)',
    survey: 'Guardian safety agreement (2026, %)'
};
const plotted = () => realMode() ? mapRecords : all;
const layerChoices = {
    'school_district_boundaries.geojson': 'School districts',
    'elementary_school_zones_2024_2025.geojson': 'Elementary zones (2024-25)',
    'middle_school_zones_2024_2025.geojson': 'Middle zones (2024-25)',
    'zip_code_boundaries.geojson': 'ZIP areas',
    'neighborhood_boundaries.geojson': 'Neighborhoods',
    'traffic_grid.geojson': 'Reported crash density (2023-25)'
};
const present = x => x !== null && x !== undefined && (typeof x !== 'string' || x.trim() !== '') && (typeof x !== 'number' || Number.isFinite(x));
const countVal = x => present(x) ? displayEsc(x) : 'Not reported';
const hasProgram = (s, p) => realMode() ? !!s.program_evidence?.[p] : s.programs?.[p] === 'available';
const sectorName = s => ({ public: 'Public', charter: 'Public charter', private: 'Private', 'early-childhood': 'Early childhood' }[s.sector] || 'Public');
const displayBand = v => v == null ? 'Insufficient evidence' : v >= 85 ? '85-100 · higher relative index' : v >= 70 ? '70-<85 · higher relative index' : v >= 55 ? '55-<70 · middle relative index' : v >= 40 ? '40-<55 · lower relative index' : '0-<40 · lower relative index';
const mapIndex = s => mapMeasure === 'research' ? s.research_index : s.map_indices?.[mapMeasure];
const listIndex = s => s.display_index !== undefined ? s.display_index : (mode === 'research' ? s.research?.composite : s.map_indices?.traffic);
const indexLegend = () => !mapMeasure ? '<span class="legend-note">Location markers show schools; numbered clusters show school counts. Select an evidence measure to view its index or reported percentage.</span>' : `<span class="legend-note"><strong>${esc(mapMeasures[mapMeasure] || 'Evidence measure')}</strong> · ${mapMeasure === 'survey' ? 'reported agreement, 0-100%' : 'relative index, 0-100'}</span>` + bands.map(b => `<span><i class="dot" style="background:${b[1]}"></i>${b[0] === 85 ? '85-100' : b[0] === 70 ? '70-<85' : b[0] === 55 ? '55-<70' : b[0] === 40 ? '40-<55' : '0-<40'}</span>`).join('') + '<span><i class="dot" style="background:#666"></i>Missing</span> <span class="legend-note">' + (mapMeasure === 'survey' ? 'Reported guardian agreement percentage, not a percentile or predicted safety.' : 'Relative measure index only (0-100), not school quality or predicted safety.') + ' Clusters count schools.</span>';
const measureOptions = () => Object.entries(mapMeasures).filter(([k]) => k !== 'research' || mode === 'research');
function updateCount() {
    const c = $('#count');
    if (c) {
        c.textContent = chosen.length;
        c.hidden = !chosen.length;
        const mapCount = $('#map-shortlist-count');
        if (mapCount) mapCount.textContent = `${chosen.length} of 4 selected`;
    }
}
const coverage = s => s.research?.coverage ?? s.observed_coverage ?? (s.evidence ? observedCount(s) : s.coverage);

// #endregion

