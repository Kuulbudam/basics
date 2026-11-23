// ======================================================================
// icons.js
// SVG icon paths, the sidebar icon for each menu label, and the icon(name, size) helper.
// ======================================================================

const ICON_PATHS = {
    grid: `<rect x='3' y='3' width='7' height='7'/><rect x='14' y='3' width='7' height='7'/><rect x='14' y='14' width='7' height='7'/><rect x='3' y='14' width='7' height='7'/>`, book: `<path d='M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z'/><path d='M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z'/>`, layers: `<polygon points='12 2 2 7 12 12 22 7 12 2'/><polyline points='2 17 12 22 22 17'/><polyline points='2 12 12 17 22 12'/>`, clip: `<path d='M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2'/><rect x='8' y='2' width='8' height='4' rx='1'/>`, cal: `<rect x='3' y='4' width='18' height='18' rx='2'/><path d='M16 2v4M8 2v4M3 10h18'/>`, bell: `<path d='M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9'/><path d='M13.73 21a2 2 0 0 1-3.46 0'/>`, user: `<path d='M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2'/><circle cx='12' cy='7' r='4'/>`, monitor: `<rect x='2' y='3' width='20' height='14' rx='2'/><path d='M8 21h8M12 17v4'/>`, clock: `<circle cx='12' cy='12' r='10'/><path d='M12 6v6l4 2'/>`, file: `<path d='M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z'/><path d='M14 2v6h6M16 13H8M16 17H8'/>`, share: `<circle cx='18' cy='5' r='3'/><circle cx='6' cy='12' r='3'/><circle cx='18' cy='19' r='3'/><path d='M8.59 13.51l6.83 3.98M15.41 6.51l-6.82 3.98'/>`, inbox: `<path d='M22 12h-6l-2 3h-4l-2-3H2'/><path d='M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z'/>`, trend: `<path d='M23 6l-9.5 9.5-5-5L1 18'/><path d='M17 6h6v6'/>`, volume: `<path d='M11 5L6 9H2v6h4l5 4z'/><path d='M19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07'/>`, bars: `<path d='M18 20V10M12 20V4M6 20v-6'/>`, users: `<path d='M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2'/><circle cx='9' cy='7' r='4'/><path d='M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75'/>`, pie: `<path d='M21.21 15.89A10 10 0 1 1 8 2.83'/><path d='M22 12A10 10 0 0 0 12 2v10z'/>`, sliders: `<path d='M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6'/>`, moon: `<path d='M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z'/>`, sun: `<circle cx='12' cy='12' r='5'/><path d='M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42'/>`, left: `<path d='M15 18l-6-6 6-6'/>`, right: `<path d='M9 18l6-6-6-6'/>`, lock: `<rect x='3' y='11' width='18' height='11' rx='2'/><path d='M7 11V7a5 5 0 0 1 10 0v4'/>`, edit: `<path d='M17 3a2.83 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5z'/>`, trash: `<path d='M3 6h18M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6M10 11v6M14 11v6M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2'/>`,
    upload: `<path d='M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12'/>`,
    chev: `<path d='M6 9l6 6 6-6'/>`,
    check: `<path d='M20 6L9 17l-5-5'/>`,
    play: `<polygon points='6 4 20 12 6 20 6 4'/>`,
    dl: `<path d='M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3'/>`
};

const icon = (n, s = 20) => `<svg width='${s}' height='${s}' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'>${ICON_PATHS[n]}</svg>`;

const NAV_ICONS = {
    Overview: 'grid', Dashboard: 'grid', Courses: 'book', Basics: 'layers', 'My Basics': 'layers', Assignments: 'clip', Schedule: 'cal', Notifications: 'bell', Profile: 'user', Lectures: 'monitor', 'Class calendar': 'clock', 'My notes': 'file', Threads: 'share', Submissions: 'inbox', 'Student progress': 'trend', Announcements: 'volume', Reports: 'bars', 'User management': 'users', Analysis: 'pie', 'System settings': 'sliders',
    'Upload scripts': 'upload'
};
