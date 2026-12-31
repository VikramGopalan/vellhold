// ---------- the icons of the worlds: own line drawings under the same names as the common ones, so every place that asks for one gets the one of the world ----------
const SIGNS = {
  toon: {
    house: '<path d="M4 11.500L12 4l8 7.500V20.500H4z"/><path d="M9.500 13v.010M14.500 13v.010M9.500 16.200q2.500 2.300 5 0"/>',
    layers: '<path d="M9 6.500L7.500 3h9L15 6.500M9 6.500h6c3.500 3 5 6 5 9 0 3.500-2.500 5.500-8 5.500s-8-2-8-5.500c0-3 1.500-6 5-9z"/><path d="M9.500 13v.010M14.500 13v.010M9.500 16q2.500 2.300 5 0"/>',
    wallet: '<path d="M3 7.500q9-2.500 18 0V19q-9 2-18 0z"/><path d="M8 12v.010M13 12v.010M8 15q2.500 2 5 0M21 11h-4v4h4"/>',
    "chart-line": '<path d="M12 2c4 3 5 7 4.500 12h-9C7 9 8 5 12 2zM7.500 11L4 15v3l3.500-2M16.500 11l3.500 4v3l-3.500-2M10 17l2 5 2-5"/><path d="M10.500 9v.010M13.500 9v.010M10.300 11.300q1.700 1.500 3.400 0"/>',
    landmark: '<path d="M3 9.500L12 4l9 5.500zM5 9.500V18M19 9.500V18M3 20.500h18V18H3z"/><path d="M10 12.500v.010M14 12.500v.010M9.800 15q2.200 2 4.400 0"/>',
    umbrella: '<path d="M2.500 12a9.500 8.500 0 0 1 19 0q-2.400-2-4.750 0-2.400-2-4.750 0-2.400-2-4.750 0-2.350-2-4.750 0z"/><path d="M12 12v6.500a2 2 0 0 0 4 0M12 3.500V2M9.500 8v.010M14.500 8v.010" fill="none"/>',
    target: '<path d="M12 2.500l2.900 6 6.600.9-4.800 4.600 1.200 6.500L12 17.400 6.100 20.500l1.200-6.500L2.500 9.400l6.600-.9z"/><path d="M10 11v.010M14 11v.010M10 13.500q2 1.600 4 0"/>',
    telescope: '<path d="M6.500 17.500L5 21.500h14l-1.500-4"/><circle cx="12" cy="10.500" r="7.500"/><path d="M9.500 9.500v.010M14.500 9.500v.010M9.500 12.500q2.500 2 5 0"/>',
    settings: '<path d="M12 2l2 3 3.500-.8.300 3.600L21 9.500 19.500 12 21 14.500l-3.200 1.700-.3 3.600L14 19l-2 3-2-3-3.500.8-.3-3.600L3 14.500 4.500 12 3 9.500l3.200-1.700.3-3.600L10 5z"/><path d="M10 11v.010M14 11v.010M10 13.500q2 1.600 4 0"/>'},
  farm: {
    house: '<path d="M4 21V10l3-5 5-2.500L17 5l3 5v11zM8 21v-8h8v8M8 13l8 8M16 13l-8 8M10.500 8h3"/>',
    layers: '<path d="M3 11h18l-2 10H5zM3 11c3-1 15-1 18 0M6 11C6 5 9 3 12 3s6 2 6 8M8.500 14.500l.5 3.500M12 14.500V18M15.500 14.500L15 18"/>',
    wallet: '<path d="M3 9l2-5h14l2 5M3 9a2.250 2.250 0 0 0 4.500 0 2.250 2.250 0 0 0 4.500 0 2.250 2.250 0 0 0 4.500 0A2.250 2.250 0 0 0 21 9M4.500 12v9M19.500 12v9M4.500 15.500h15M7.500 9L9 4M16.500 9L15 4"/>',
    "chart-line": '<path d="M12 22V9M12 9c-2-2-2-5 0-7 2 2 2 5 0 7zM12 14c-3 0-5-1.500-5-4.500 3 0 5 1.500 5 4.500zM12 14c3 0 5-1.500 5-4.500-3 0-5 1.500-5 4.500zM12 19c-3 0-5-1.500-5-4.500 3 0 5 1.500 5 4.500zM12 19c3 0 5-1.500 5-4.500-3 0-5 1.500-5 4.500z"/>',
    landmark: '<path d="M9 21l1.500-10h3L15 21zM7 21h10"/><circle cx="12" cy="8.500" r="1.500"/><path d="M12 7V1.500l3 1V6M13.500 8.500H20l-1 3h-4M12 10v5M10.500 8.500H4l1-3h4"/>',
    umbrella: '<path d="M3 21V11l9-7 9 7v10zM3 11h18M12 4v17M7.500 7.500V21M16.500 7.500V21M3 16h18"/>',
    target: '<path d="M12 7c-2-2-8-2-8 5 0 5 3.500 9.500 6 9.500 1 0 1.200-.5 2-.5s1 .5 2 .5c2.500 0 6-4.500 6-9.500 0-7-6-7-8-5zM12 7c0-2.500 1-4.500 3.500-5M8 10.500c-1 .5-1.300 1.500-1.300 2.500"/>',
    telescope: '<path d="M2 19h20M5.500 19a6.500 6.500 0 0 1 13 0M12 3v5M3.500 8.500l3 3M20.500 8.500l-3 3M1.500 15h2.500M20 15h2.500M7 22.500h10"/>',
    settings: '<path d="M14.500 6.500a4.500 4.500 0 0 1 6-4l-3 3 1 2 2 1 3-3a4.500 4.500 0 0 1-6.500 5L6.500 21a2.500 2.500 0 0 1-3.500-3.500L13.500 7M5 19.200v.010"/>'}};
// what a chart is made of in each world: windows, rain, streaks, waves, rows of plants under the line
const CLOTH = {
  toon: '<pattern id="tx" width="14" height="14" patternUnits="userSpaceOnUse"><circle cx="3.500" cy="3.500" r="1.900" fill="var(--accent)" fill-opacity=".3"/><circle cx="10.500" cy="10.500" r="1.900" fill="var(--accent)" fill-opacity=".3"/></pattern>',
  farm: '<pattern id="tx" width="22" height="24" patternUnits="userSpaceOnUse"><path d="M11 20V8M11 13C7 13 5 10 5 7c4 0 6 2 6 6zM11 13c4 0 6-3 6-6-4 0-6 2-6 6z" fill="var(--accent)" fill-opacity=".22" stroke="var(--accent)" stroke-opacity=".25"/></pattern>'};
