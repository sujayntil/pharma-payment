// Credit period: a bill is overdue once it is this many days old.
// Same rule as the server (backend/app/credit.py): 30 days, 45 for distributors.
export const DEFAULT_CREDIT_DAYS = 30;
export const creditDaysFor = (customerType) => (/distributor/i.test(customerType || '') ? 45 : DEFAULT_CREDIT_DAYS);
