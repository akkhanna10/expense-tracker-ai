const globalConfig = window.__APP_CONFIG__ || {};
export const API_BASE = (globalConfig.API_BASE || '/api/v1').replace(/\/$/, '');
