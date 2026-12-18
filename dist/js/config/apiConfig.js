const isLocalHost =
  typeof window !== 'undefined' &&
  (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1');

export const API_CONFIG = {
  // Cổng mặc định của Backend Spring Boot theo application.properties
  // BASE_URL: "https://mayflower-aspect-profusely.ngrok-free.dev/api",
  // BASE_URL: "https://hoa-backend-xzak.onrender.com/api",
  BASE_URL: isLocalHost
    ? 'http://localhost:8081/api'
    : 'https://hoa-backend-xzak.onrender.com/api',
  DOMAINS: {
    auth: 'hybrid',
    users: 'api',
  },
};

export default API_CONFIG;
