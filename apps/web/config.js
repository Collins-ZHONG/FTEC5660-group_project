// FastAPI serves this page at /app/ and student/matching routes at /api/v1.
// Opening index.html directly keeps the synthetic mock flow.
window.RESEARCHFIT_API = location.pathname.startsWith("/app/") ? "/api/v1" : "";
