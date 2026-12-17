/* Accessible, reusable phone input. The server remains authoritative via phonenumbers. */
(() => {
  'use strict';
  const featuredCountries = [
    {region:'BR',dial:'55',label:'Brasil +55'}, {region:'US',dial:'1',label:'EUA/Canadá +1'},
    {region:'PT',dial:'351',label:'Portugal +351'}, {region:'GB',dial:'44',label:'Reino Unido +44'},
    {region:'AR',dial:'54',label:'Argentina +54'}, {region:'CL',dial:'56',label:'Chile +56'},
    {region:'UY',dial:'598',label:'Uruguai +598'}, {region:'PY',dial:'595',label:'Paraguai +595'},
  ];
  const dialCodes = '1 7 20 27 30 31 32 33 34 36 39 40 41 43 44 45 46 47 48 49 51 52 53 54 55 56 57 58 60 61 62 63 64 65 66 81 82 84 86 90 91 92 93 94 95 98 211 212 213 216 218 220 221 222 223 224 225 226 227 228 229 230 231 232 233 234 235 236 237 238 239 240 241 242 243 244 245 246 247 248 249 250 251 252 253 254 255 256 257 258 260 261 262 263 264 265 266 267 268 269 290 291 297 298 299 350 351 352 353 354 355 356 357 358 359 370 371 372 373 374 375 376 377 378 380 381 382 383 385 386 387 389 420 421 423 500 501 502 503 504 505 506 507 508 509 590 591 592 593 594 595 596 597 598 599 670 672 673 674 675 676 677 678 679 680 681 682 683 685 686 687 688 689 690 691 692 800 808 850 852 853 855 856 870 878 880 881 882 883 886 888 960 961 962 963 964 965 966 967 968 970 971 972 973 974 975 976 977 979 992 993 994 995 996 998'.split(' ');
  const featuredCodes=new Set(featuredCountries.map(item=>item.dial));
  const countries=[...featuredCountries,...dialCodes.filter(code=>!featuredCodes.has(code))
    .map(dial=>({region:`DDI${dial}`,dial,label:`DDI +${dial}`}))];
  const ddds = new Set('11 12 13 14 15 16 17 18 19 21 22 24 27 28 31 32 33 34 35 37 38 41 42 43 44 45 46 47 48 49 51 53 54 55 61 62 63 64 65 66 67 68 69 71 73 74 75 77 79 81 82 83 84 85 86 87 88 89 91 92 93 94 95 96 97 98 99'.split(' '));
  const digitsOnly = value => String(value || '').replace(/\D/g, '');

  function brazilMask(digits) {
    const d = digits.slice(0, 11);
    if (d.length <= 2) return d ? `(${d}` : '';
    const area = `(${d.slice(0,2)}) `, local = d.slice(2);
    if (local.length <= 4) return area + local;
    if (local.length <= 8) return area + local.slice(0,4) + '-' + local.slice(4);
    return area + local.slice(0,5) + '-' + local.slice(5);
  }

  function sourceValue(value, selected) {
    const original = String(value || '').trim();
    const digits = digitsOnly(original);
    if (original.startsWith('+') || original.startsWith('00')) {
      const international = original.startsWith('00') ? digits.slice(2) : digits;
      const country = [...countries].sort((a,b)=>b.dial.length-a.dial.length)
        .find(item=>international.startsWith(item.dial));
      if (!country) return {country:selected, national:digits, unsupported:true};
      return {country, national:international.slice(country.dial.length)};
    }
    if (selected.region === 'BR' && digits.startsWith('55') && [12,13].includes(digits.length))
      return {country:selected, national:digits.slice(2)};
    if (selected.region !== 'BR' && digits.startsWith(selected.dial) && digits.length > selected.dial.length + 6)
      return {country:selected, national:digits.slice(selected.dial.length)};
    return {country:selected, national:digits};
  }

  function validation(country, digits) {
    if (country.region === 'BR') {
      if (digits.length < 2) return 'Informe o DDD.';
      if (!ddds.has(digits.slice(0,2))) return 'Informe um DDD brasileiro válido.';
      if (digits.length < 11) return 'Complete o celular com DDD e nove dígitos.';
      if (digits.length > 11 || digits[2] !== '9') return 'Informe um celular brasileiro com nove dígitos.';
      return '';
    }
    if (digits.length < 7) return 'Informe o código de área e o número completo.';
    if (digits.length > 12) return 'Confira o telefone informado.';
    return '';
  }

  function attach(input) {
    if (!input || input.dataset.phoneReady === 'true') return null;
    input.dataset.phoneReady = 'true';
    const countrySelect = document.createElement('select');
    countrySelect.className = 'aurora-phone-country aurora-select';
    countrySelect.setAttribute('aria-label', 'Código internacional do país');
    countries.forEach(item=>{const option=document.createElement('option');option.value=item.region;option.textContent=`+${item.dial}`;option.setAttribute('aria-label',item.label);countrySelect.append(option);});
    countrySelect.value = 'BR';
    const error = document.createElement('small');
    error.className = 'aurora-phone-error'; error.id = `phone-error-${Math.random().toString(36).slice(2)}`;
    error.setAttribute('role','status');
    input.insertAdjacentElement('beforebegin', countrySelect);
    input.insertAdjacentElement('afterend', error);
    input.setAttribute('autocomplete','tel-national');
    input.setAttribute('inputmode','tel');
    input.setAttribute('aria-label',input.getAttribute('aria-label') || 'Telefone com DDD');
    input.setAttribute('aria-describedby',error.id);
    input.placeholder = '(DD) 9xxxx-xxxx';
    const wrapper=document.createElement('div');wrapper.className='aurora-phone-control';
    countrySelect.parentNode.insertBefore(wrapper,countrySelect);wrapper.append(countrySelect,input);
    let country=countries[0];

    function formatAndValidate(raw, cursor=null) {
      const parsed=sourceValue(raw,country);
      if(parsed.unsupported){const message=input.required||digitsOnly(raw)?'Selecione um país compatível ou informe o número com DDI.':'';error.textContent=message;input.setCustomValidity(message);input.setAttribute('aria-invalid',String(Boolean(message)));return false;}
      country=parsed.country;countrySelect.value=country.region;
      const local=parsed.national;
      const beforeDigits=cursor===null?null:digitsOnly(String(raw).slice(0,cursor)).length;
      const displayed=country.region==='BR'?brazilMask(local):local;
      input.value=displayed;
      if(beforeDigits!==null){let seen=0,pos=displayed.length;for(let i=0;i<displayed.length;i++){if(/\d/.test(displayed[i]))seen++;if(seen>=beforeDigits){pos=i+1;break;}}input.setSelectionRange(pos,pos);}
      const invalid=validation(country,local),message=(input.required||local)?invalid:'';
      error.textContent=message;input.setCustomValidity(message);input.setAttribute('aria-invalid',String(Boolean(message)));
      return !message;
    }
    input.addEventListener('input',()=>formatAndValidate(input.value,input.selectionStart));
    countrySelect.addEventListener('change',()=>{country=countries.find(item=>item.region===countrySelect.value)||countries[0];formatAndValidate(input.value,input.selectionStart);input.dispatchEvent(new Event('input',{bubbles:true}));});
    const initial=sourceValue(input.value,country);country=initial.country;countrySelect.value=country.region;
    formatAndValidate(initial.national);
    input.dataset.phoneCanonical = '';
    const getValue=()=>{
      const parsed=sourceValue(input.value,country);
      if(parsed.unsupported||validation(parsed.country,parsed.national))return '';
      return '+'+parsed.country.dial+parsed.national;
    };
    const form=input.form, submit=form && (form.querySelector('button[type="submit"]') || document.querySelector(`[form="${form.id}"][type="submit"]`));
    const refreshSubmit=()=>{if(submit&&input.required)submit.disabled=!form.checkValidity()||!getValue();};
    input.addEventListener('input',refreshSubmit);countrySelect.addEventListener('change',refreshSubmit);
    if(form){form.addEventListener('input',refreshSubmit);form.addEventListener('change',refreshSubmit);queueMicrotask(refreshSubmit);}
    return {input,countrySelect,error,getValue,valid:()=>Boolean(getValue()),formatAndValidate,refresh:refreshSubmit};
  }

  function display(value) {
    const d=digitsOnly(value);
    if(d.startsWith('55')&&(d.length===12||d.length===13))return brazilMask(d.slice(2)).replace(/^\(/,'+55 (');
    if(d.length===11&&ddds.has(d.slice(0,2))&&d[2]==='9')return brazilMask(d).replace(/^\(/,'+55 (');
    const country=[...countries].sort((a,b)=>b.dial.length-a.dial.length).find(item=>d.startsWith(item.dial));
    if(country)return `+${country.dial} ${d.slice(country.dial.length)}`;
    return value || 'Telefone não informado';
  }

  window.AuroraPhone={attach,display,brazilMask,validation,sourceValue,countries};
})();
