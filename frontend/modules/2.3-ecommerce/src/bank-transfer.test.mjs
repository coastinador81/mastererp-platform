import test from 'node:test';
import assert from 'node:assert/strict';
import {bankTransferFromForm,bankTransferError,isGenericBankTransfer} from './bank-transfer.mjs';
test('international transfer uses account instructions without Venezuelan payer fields',()=>{
 const form=new FormData();
 for(const [key,value] of Object.entries({transferFormat:'international',transferHolder:'Salas',transferDetails:'IBAN PT50 QA account',transferShowConfirmation:'on'}))form.set(key,value);
 const transfer=bankTransferFromForm(form);
 assert.equal(transfer.schemaVersion,2);assert.equal(bankTransferError(transfer),'');
 assert.equal(isGenericBankTransfer({paymentDetails:{bankTransfer:transfer}}),true);
 assert.equal(transfer.document,undefined);assert.equal(transfer.showOnConfirmation,true);
 assert.notEqual(bankTransferError({...transfer,accountDetails:''}),'');
});
test('legacy bank configuration remains intact until explicitly upgraded',()=>{
 const form=new FormData();for(const [key,value] of Object.entries({transferDocument:'V12345678',transferBankCode:'0102',transferAccount:'01021234567890123456',transferHolder:'Titular'}))form.set(key,value);
 const transfer=bankTransferFromForm(form);assert.equal(transfer.schemaVersion,undefined);assert.equal(transfer.document,'V12345678');assert.equal(bankTransferError(transfer),'');
});
