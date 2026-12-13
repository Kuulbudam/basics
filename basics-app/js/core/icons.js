// ======================================================================
// icons.js
// SVG icon paths, the sidebar icon for each menu label, and the icon(name, size) helper.
//
// Style: a bold rounded outline plus ONE accent shape (class "f"). The accent
// is drawn slightly offset (see css/layout.css, "Stylized icons"): a faint
// shadow normally, the accent colour on hover and on the active page.
// ======================================================================

const ICON_PATHS = {
    grid: `<rect class='f' x='3.5' y='3.5' width='7.5' height='7.5' rx='2.5'/><rect x='3.5' y='3.5' width='7.5' height='7.5' rx='2.5'/><circle cx='17.25' cy='7.25' r='3.75'/><rect x='3.5' y='13' width='7.5' height='7.5' rx='2.5'/><path d='M17.25 13.5v7M13.75 17h7'/>`,
    book: `<path class='f' d='M15 3v7.5l2.2-1.6 2.3 1.6V3z'/><path d='M3.5 5.5c2.8-.9 5.6-.6 8.5 1.2 2.9-1.8 5.7-2.1 8.5-1.2v13c-2.8-.9-5.6-.6-8.5 1.2-2.9-1.8-5.7-2.1-8.5-1.2zM12 6.7v13'/>`,
    layers: `<path class='f' d='M12 3l8.5 4.5L12 12 3.5 7.5z'/><path d='M12 3l8.5 4.5L12 12 3.5 7.5zM3.5 12l8.5 4.5 8.5-4.5M3.5 16.5L12 21l8.5-4.5'/>`,
    clip: `<circle class='f' cx='17.5' cy='17.5' r='4'/><path d='M15 4.5h1.5A2.5 2.5 0 0 1 19 7v4M9 4.5H7.5A2.5 2.5 0 0 0 5 7v11.5A2.5 2.5 0 0 0 7.5 21H12'/><rect x='8.5' y='2.5' width='6.5' height='4' rx='1.6'/><circle cx='17.5' cy='17.5' r='4'/><path d='M15.8 17.6l1.2 1.2 2.4-2.4M8.5 11.5h5'/>`,
    cal: `<rect class='f' x='13' y='13' width='4.5' height='4.5' rx='1.2'/><rect x='3.5' y='4.5' width='17' height='16' rx='3.5'/><path d='M8 2.5v4M16 2.5v4M3.5 9.5h17M7.5 13.5h1.5M7.5 17h1.5'/><rect x='13' y='13' width='4.5' height='4.5' rx='1.2'/>`,
    bell: `<circle class='f' cx='18' cy='5' r='3.2'/><path d='M6 16.5V11a6 6 0 0 1 8-5.7M18 10.5v6l1.5 2h-15M10 21.5h4'/><circle cx='18' cy='5' r='3.2'/>`,
    user: `<path class='f' d='M4.5 21a7.5 7.5 0 0 1 15 0z'/><circle cx='12' cy='8' r='4'/><path d='M4.5 21a7.5 7.5 0 0 1 15 0z'/>`,
    monitor: `<path class='f' d='M10 7.5l5 2.75-5 2.75z'/><rect x='2.5' y='3.5' width='19' height='13.5' rx='3'/><path d='M8.5 21h7M12 17v4M10 7.5l5 2.75-5 2.75z'/>`,
    clock: `<path class='f' d='M12 12V3.5A8.5 8.5 0 0 1 20.5 12z'/><circle cx='12' cy='12' r='8.5'/><path d='M12 7v5l3.5 2'/>`,
    file: `<path class='f' d='M13.5 3v5.5H19z'/><path d='M7 3h6.5L19 8.5V18a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V6a3 3 0 0 1 3-3zM13.5 3v5.5H19M8.5 13h7M8.5 16.5h4.5'/>`,
    share: `<circle class='f' cx='6.5' cy='12' r='3'/><circle cx='6.5' cy='12' r='3'/><circle cx='17.5' cy='5.5' r='2.5'/><circle cx='17.5' cy='18.5' r='2.5'/><path d='M9.2 13.4l6 3.6M15.2 6.9l-6 3.6'/>`,
    inbox: `<path class='f' d='M3.5 13h5l1.5 2.5h4l1.5-2.5h5v4.5a3 3 0 0 1-3 3h-11a3 3 0 0 1-3-3z'/><path d='M3.5 13l2.6-6.6A2.5 2.5 0 0 1 8.4 5h7.2a2.5 2.5 0 0 1 2.3 1.4l2.6 6.6v4.5a3 3 0 0 1-3 3h-11a3 3 0 0 1-3-3zM3.5 13h5l1.5 2.5h4l1.5-2.5h5'/>`,
    trend: `<path class='f' d='M3 19l6-6.5 4 3.5L21 7.5V21H3z'/><path d='M3 18l6-6 4 3.5L21 7M15.5 7H21v5.5'/>`,
    volume: `<path class='f' d='M13 5L7.5 9H5a1.5 1.5 0 0 0-1.5 1.5v3A1.5 1.5 0 0 0 5 15h2.5L13 19z'/><path d='M13 5L7.5 9H5a1.5 1.5 0 0 0-1.5 1.5v3A1.5 1.5 0 0 0 5 15h2.5L13 19zM16.5 9.5a3.5 3.5 0 0 1 0 5M19 7a7 7 0 0 1 0 10'/>`,
    bars: `<rect class='f' x='10' y='3.5' width='4.5' height='17' rx='2.25'/><rect x='3.5' y='11.5' width='4.5' height='9' rx='2.25'/><rect x='10' y='3.5' width='4.5' height='17' rx='2.25'/><rect x='16.5' y='8' width='4.5' height='12.5' rx='2.25'/>`,
    users: `<circle class='f' cx='9' cy='8' r='3.5'/><circle cx='9' cy='8' r='3.5'/><path d='M2.5 20.5c.9-3.4 3.4-5.2 6.5-5.2s5.6 1.8 6.5 5.2M16 4.6a3.5 3.5 0 0 1 0 6.8M18 15.4c1.7.7 2.9 2.3 3.5 5.1'/>`,
    pie: `<path class='f' d='M13 2.5V11h8.5A8.5 8.5 0 0 0 13 2.5z'/><path d='M13 2.5V11h8.5A8.5 8.5 0 0 0 13 2.5zM19.8 15A8.5 8.5 0 1 1 9.5 4'/>`,
    sliders: `<circle class='f' cx='15' cy='7' r='2.6'/><circle class='f' cx='9' cy='17' r='2.6'/><path d='M3.5 7h9M17.6 7h2.9M3.5 17h2.9M11.6 17h8.9'/><circle cx='15' cy='7' r='2.6'/><circle cx='9' cy='17' r='2.6'/>`,
    moon: `<path class='f' d='M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z'/><path d='M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z'/>`,
    sun: `<circle class='f' cx='12' cy='12' r='4'/><circle cx='12' cy='12' r='4'/><path d='M12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4'/>`,
    left: `<path d='M14.5 6l-6 6 6 6'/>`,
    right: `<path d='M9.5 6l6 6-6 6'/>`,
    lock: `<rect class='f' x='4.5' y='10.5' width='15' height='10' rx='3'/><rect x='4.5' y='10.5' width='15' height='10' rx='3'/><path d='M8 10.5V8a4 4 0 0 1 8 0v2.5M12 14.5v2'/>`,
    edit: `<path class='f' d='M15.5 4.5l4 4L9 19l-5 1 1-5z'/><path d='M15.5 4.5l4 4L9 19l-5 1 1-5zM13 7l4 4'/>`,
    trash: `<path class='f' d='M6 7h12l-1 11.5a2.5 2.5 0 0 1-2.5 2.5h-5A2.5 2.5 0 0 1 7 18.5z'/><path d='M4 7h16M6 7l1 11.5A2.5 2.5 0 0 0 9.5 21h5a2.5 2.5 0 0 0 2.5-2.5L18 7M9.5 7V4.5h5V7M10 11v6M14 11v6'/>`,
    camera: `<path class='f' d='M3 8.5A2.5 2.5 0 0 1 5.5 6h2l1.5-2h6l1.5 2h2A2.5 2.5 0 0 1 21 8.5v9a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z'/><path d='M3 8.5A2.5 2.5 0 0 1 5.5 6h2l1.5-2h6l1.5 2h2A2.5 2.5 0 0 1 21 8.5v9a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z'/><circle cx='12' cy='13' r='3.5'/>`,
    upload: `<path class='f' d='M4 15v2.5a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3V15z'/><path d='M4 15v2.5a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3V15M12 15V3.5M7.5 8L12 3.5 16.5 8'/>`,
    dl: `<path class='f' d='M4 15v2a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3v-2z'/><path d='M4 15v2a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3v-2M12 4v11M7.5 10.5L12 15l4.5-4.5'/>`,
    chev: `<path d='M6.5 9.5l5.5 5.5 5.5-5.5'/>`,
    check: `<path d='M5 12.5l4.5 4.5L19 7.5'/>`,
    play: `<path d='M7 4.5v15l12.5-7.5z' fill='currentColor'/>`,
    cash: `<rect class='f' x='9' y='9' width='6' height='6' rx='3'/><rect x='2.5' y='5.5' width='19' height='13' rx='3'/><circle cx='12' cy='12' r='3'/><path d='M6 9v.01M18 15v.01'/>`,
    box: `<path class='f' d='M3.5 8L12 12.5V21L3.5 16.5z'/><path d='M12 3l8.5 4.5v9L12 21l-8.5-4.5v-9zM3.5 7.5L12 12l8.5-4.5M12 12v9'/>`,
    heart: `<path class='f' d='M12 20s-7.5-4.6-7.5-10A4.5 4.5 0 0 1 12 7.3'/><path d='M12 20s-7.5-4.6-7.5-10A4.5 4.5 0 0 1 12 7.3 4.5 4.5 0 0 1 19.5 10c0 5.4-7.5 10-7.5 10z'/>`,
    shield: `<path class='f' d='M12 3v18c-4.5-1.8-7.5-5.3-7.5-10V6z'/><path d='M12 3l7.5 3v5c0 4.7-3 8.2-7.5 10-4.5-1.8-7.5-5.3-7.5-10V6zM9 12l2 2 4-4'/>`,
    office: `<rect class='f' x='13' y='9' width='7.5' height='11.5' rx='1.5'/><path d='M3.5 20.5h17M5 20.5V5a1.5 1.5 0 0 1 1.5-1.5h6A1.5 1.5 0 0 1 14 5v15.5M14 9h5a1.5 1.5 0 0 1 1.5 1.5v10M7.5 7.5h3M7.5 11h3M7.5 14.5h3'/>`,
    inbox2: `<path class='f' d='M4 13h4l1.5 2.5h5L16 13h4v5a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 18z'/><path d='M4 13l2-7.5A2 2 0 0 1 8 4h8a2 2 0 0 1 2 1.5L20 13v5a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 18zM9 8.5h6'/>`,
    home: `<path class='f' d='M9.5 20.5v-6h5v6'/><path d='M3.5 11L12 4l8.5 7M5.5 9.5v11h13v-11'/>`,
    x: `<path d='M6 6l12 12M18 6L6 18'/>`,
    plus: `<path d='M12 5v14M5 12h14'/>`,
    cap: `<path class='f' d='M12 4L2.5 9 12 14l9.5-5z'/><path d='M12 4L2.5 9 12 14l9.5-5zM6.5 11.2v4.6c0 1.4 2.5 3.2 5.5 3.2s5.5-1.8 5.5-3.2v-4.6M21.5 9v5.5'/>`,
    marker: `<path class='f' d='M4 21h9.5l-2-3H6z'/><path d='M14.5 3.5l6 6-8 8H8.5v-4zM12 6l6 6M8.5 17.5L6 21h7.5'/>`,
    search: `<circle class='f' cx='11' cy='11' r='6.5'/><circle cx='11' cy='11' r='6.5'/><path d='M16 16l4.5 4.5'/>`,
    panel: `<rect class='f' x='3.5' y='4' width='6' height='16' rx='2.5'/><rect x='3.5' y='4' width='17' height='16' rx='3'/><path d='M9.5 4v16'/>`,
    out: `<path class='f' d='M4 6a2 2 0 0 1 2-2h5v16H6a2 2 0 0 1-2-2z'/><path d='M11 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5M15 8l4 4-4 4M19 12H9'/>`,
    palette: `<path class='f' d='M12 3.5a8.5 8.5 0 1 0 0 17c1.3 0 1.8-1 1.3-2-.6-1.3.2-2.5 1.7-2.5H18a2.5 2.5 0 0 0 2.5-2.5A8.5 8.5 0 0 0 12 3.5z'/><path d='M12 3.5a8.5 8.5 0 1 0 0 17c1.3 0 1.8-1 1.3-2-.6-1.3.2-2.5 1.7-2.5H18a2.5 2.5 0 0 0 2.5-2.5A8.5 8.5 0 0 0 12 3.5z'/><circle cx='8' cy='11' r='1' fill='currentColor'/><circle cx='11' cy='7.5' r='1' fill='currentColor'/><circle cx='15.5' cy='8.5' r='1' fill='currentColor'/>`
};

const icon = (n, s = 20) => `<svg width='${s}' height='${s}' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'>${ICON_PATHS[n] || ''}</svg>`;

// The Basics logo: a black disc with the white atom (path #atomP lives in index.html).
const brandMark = (cls = 'mk') => `<svg class='${cls}' viewBox='0 0 100 100' aria-hidden='true'><circle class='mc' cx='50' cy='50' r='49'/><use class='ma' href='#atomP'/></svg>`;

const NAV_ICONS = {
    Overview: 'grid', Dashboard: 'grid', Courses: 'book', 'My courses': 'book', Basics: 'layers', 'My Basics': 'layers', Assignments: 'clip', Schedule: 'cal', Notifications: 'bell', Profile: 'user', Lectures: 'monitor', 'Class calendar': 'clock', 'My notes': 'file', Threads: 'share', Submissions: 'inbox', 'Student progress': 'trend', Announcements: 'volume', Reports: 'bars', 'User management': 'users', Analysis: 'pie', 'System settings': 'sliders',
    'Upload scripts': 'upload',
    'School overview': 'bars', Staff: 'users', Roles: 'lock', Students: 'cap', Fees: 'cash', Expenses: 'clip', Payroll: 'cash',
    Attendance: 'check', Results: 'trend', 'School office': 'office', 'My requests': 'inbox2', 'School notices': 'volume',
    'Audit log': 'shield', Home: 'home', 'Report cards': 'file',
    'University overview': 'bars', 'Course catalogue': 'book', 'Lecture attendance': 'check', Registration: 'clip',
    Office: 'office', Notices: 'volume', 'School settings': 'sliders', 'University settings': 'sliders',
    'Exam prep': 'cap', 'Question bank': 'file', 'My fees': 'cash'
};
