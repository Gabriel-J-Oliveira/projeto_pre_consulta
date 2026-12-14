const test = require('node:test');
const assert = require('node:assert/strict');
global.window = global;
require('../preconsultas/static/preconsultas/aurora_phone.js');
const phone = global.AuroraPhone;
const brazil = phone.countries.find(country => country.region === 'BR');

test('progressive Brazilian input masks DDD and mobile digits', () => {
  assert.equal(phone.brazilMask('4'), '(4');
  assert.equal(phone.brazilMask('44'), '(44');
  assert.equal(phone.brazilMask('119'), '(11) 9');
  assert.equal(phone.brazilMask('1199900'), '(11) 9990-0');
  assert.equal(phone.brazilMask('11999000101'), '(11) 99900-0101');
});

test('pasting formatted, local and +55 values resolves to the same national display', () => {
  for (const input of ['(11) 99900-0101', '11999000101', '+55 11 99900-0101', '5511999000101']) {
    const parsed = phone.sourceValue(input, brazil);
    assert.equal(parsed.national, '11999000101');
    assert.equal(phone.validation(parsed.country, parsed.national), '');
  }
});

test('DDD and incomplete-number feedback is specific', () => {
  assert.match(phone.validation(brazil, '4'), /DDD/);
  assert.match(phone.validation(brazil, '10998287416'), /DDD.*válido/);
  assert.match(phone.validation(brazil, '1199900'), /Complete o celular/);
});

test('patient-facing confirmation formats canonical and legacy Brazilian numbers', () => {
  assert.equal(phone.display('5511999000101'), '+55 (11) 99900-0101');
  assert.equal(phone.display('11999000101'), '+55 (11) 99900-0101');
});
