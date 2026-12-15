import { apiRequest } from './apiRequest';

const API_URL = 'api';

export const NEW_TASK_ANSVARLIG = 'NEW_TASK_ANSVARLIG';
export const NEW_TASK_USER = 'NEW_TASK_USER';
export const NEW_BOOKING_ANSVARLIG = 'NEW_BOOKING_ANSVARLIG';
export const NEW_BOOKING_USER = 'NEW_BOOKING_USER';
export const CANCEL_BOOKING_ANSVARLIG = 'CANCEL_BOOKING_ANSVARLIG';
export const CANCEL_BOOKING_USER = 'CANCEL_BOOKING_USER';

export const deleteMail = (data) => {
  return apiRequest({ method: 'delete', url: `${API_URL}/mail/delete/${data.id}` });
};

export const sendWelcomeMail = (forloebId, content) => {
  return apiRequest({ method: 'post', url: `${API_URL}/forloeb/${forloebId}/send-welcome`, data: content });
};