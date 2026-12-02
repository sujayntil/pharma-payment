import axiosClient from './axiosClient';

/** Insights page (Admin, read-only figures + MR targets). */
export const insightsApi = {
  // Customer health back-test (Admin only): AI judgement on a past day vs what happened after.
  async healthBacktests() {
    const response = await axiosClient.get('/admin/health/backtests');
    return response.data;
  },
  async startHealthBacktest(payload) {
    const response = await axiosClient.post('/admin/health/backtests', payload);
    return response.data;
  },
  async healthBacktest(id) {
    const response = await axiosClient.get(`/admin/health/backtests/${id}`);
    return response.data;
  },
  async stopHealthBacktest(id) {
    const response = await axiosClient.post(`/admin/health/backtests/${id}/stop`);
    return response.data;
  },
  exportHealthBacktest(id) {
    return axiosClient.get(`/admin/health/backtests/${id}/export`, { responseType: 'blob', timeout: 120000 });
  },
  async summary(params) {
    const response = await axiosClient.get('/admin/insights', { params });
    return response.data;
  },
  async records(params) {
    const response = await axiosClient.get('/admin/insights/records', { params });
    return response.data;
  },
  /** Active / started / stopped customers for the period (vs the compared one). */
  async customerChange(params) {
    const response = await axiosClient.get('/admin/insights/customer-change', { params });
    return response.data;
  },
  async customer(customerId) {
    const response = await axiosClient.get(`/admin/insights/customers/${customerId}`);
    return response.data;
  },
  async targets(month) {
    const response = await axiosClient.get('/admin/insights/targets', { params: month ? { month } : {} });
    return response.data;
  },
  async saveTargets(month, targets) {
    const response = await axiosClient.put('/admin/insights/targets', { month, targets });
    return response.data;
  },
};
