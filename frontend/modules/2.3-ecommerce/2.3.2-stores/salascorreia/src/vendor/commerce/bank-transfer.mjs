export const isGenericBankTransfer = configuration => configuration?.paymentDetails?.bankTransfer?.schemaVersion === 2;
export function bankTransferFromForm(form) {
  const text = key => String(form.get(key) || '').trim();
  if (form.get('transferFormat') === 'international') return {
    schemaVersion: 2, accountHolder: text('transferHolder'), accountDetails: text('transferDetails'),
    bankAddress: text('transferBankAddress'), customerInformation: text('transferInformation'),
    showOnConfirmation: form.has('transferShowConfirmation'),
  };
  return {document:text('transferDocument'),bankCode:text('transferBankCode'),bankName:text('transferBankName'),accountNumber:text('transferAccount'),accountHolder:text('transferHolder')};
}
export function bankTransferError(transfer) {
  if (transfer.schemaVersion === 2) return transfer.accountHolder.length < 2 || transfer.accountHolder.length > 120 || transfer.accountDetails.length < 5 || transfer.accountDetails.length > 1500 || transfer.bankAddress.length > 500 || transfer.customerInformation.length > 1000
    ? 'Completa el titular y los datos bancarios. Revisa la longitud de las instrucciones.' : '';
  return !/^[VEJG]-?\d{6,12}$/i.test(transfer.document)||!/^\d{10,30}$/.test(transfer.accountNumber)||!/^\d{4}$/.test(transfer.bankCode)
    ? 'Revisa los datos bancarios existentes o actualízalos al formato internacional.' : '';
}
