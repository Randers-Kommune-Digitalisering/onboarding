import { apiRequest } from './apiRequest';

let CACHED_USER_INFO = null;
let IN_FLIGHT_USER_INFO_PROMISE = null;

const ROLE_ADMIN = 'Admin';
const ROLE_MEDARBEJDER = 'Medarbejder';
const ROLE_PUBLIC = 'Public';

function toArray(value) {
    return Array.isArray(value) ? value : [];
}

function defaultPublicUserInfo() {
    return {
        roles: [ROLE_PUBLIC],
        isAdmin: false,
        isMedarbejder: false,
    };
}

function normalizeEmail(email) {
    if (typeof email !== 'string') {
        return email;
    }

    return email.trim().toLowerCase();
}

function normalizeUserInfo(rawUserInfo) {
    // Default roles (incl. Medarbejder) are added by the backend, so that the
    // frontend and backend authorization always agree.
    const roles = toArray(rawUserInfo?.roles);
    const isAdmin = roles.includes(ROLE_ADMIN);
    const isMedarbejder = roles.includes(ROLE_MEDARBEJDER);

    return {
        ...(rawUserInfo ?? {}),
        email: normalizeEmail(rawUserInfo?.email),
        roles,
        isAdmin,
        isMedarbejder,
    };
}

export const getUserInfoFromBackend = () => {
    // Leading slash avoids route-relative requests like /forloeb-overview/api/userinfo
    return apiRequest({ method: 'get', url: '/api/userinfo' });
}

export async function getUserInfo() {
    if (CACHED_USER_INFO) {
        return CACHED_USER_INFO;
    }

    if (IN_FLIGHT_USER_INFO_PROMISE) {
        return IN_FLIGHT_USER_INFO_PROMISE;
    }

    IN_FLIGHT_USER_INFO_PROMISE = (async () => {
        console.log('Fetching user info from backend...');
        try {
            const response = await getUserInfoFromBackend();
            const normalized = normalizeUserInfo(response?.data);
            CACHED_USER_INFO = normalized;
            return normalized;
        } catch (error) {
            console.warn('No user info:', error);
            const fallback = defaultPublicUserInfo();
            CACHED_USER_INFO = fallback;
            return fallback;
        } finally {
            IN_FLIGHT_USER_INFO_PROMISE = null;
        }
    })();

    return IN_FLIGHT_USER_INFO_PROMISE;
}