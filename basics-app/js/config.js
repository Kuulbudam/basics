// ======================================================================
// config.js
// Where the Basics server lives. Leave apiBase empty and the app works it out:
//   * opened from the server itself (http://127.0.0.1:8000/app/)  -> same address
//   * opened from VS Code Live Server or a file                   -> http://127.0.0.1:8000
// Set it explicitly when the server is hosted somewhere else, for example:
//   window.BASICS_CONFIG = { apiBase: "https://api.myschool.com" };
// ======================================================================
window.BASICS_CONFIG = window.BASICS_CONFIG || { apiBase: '' };
