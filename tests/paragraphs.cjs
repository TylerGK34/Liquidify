const assert = require('node:assert/strict');
const html = require('node:fs').readFileSync(__dirname + '/../Liquidify.html','utf8');
const split = Function(html.slice(html.indexOf('function splitEssay('),html.indexOf('function splitText('))+'return splitEssay')();
const paragraphs = Array.from({length:20},(_,i)=>('Paragraph '+i+' has these five words and another three words. ').repeat(10).trim());
const mixed = paragraphs.join('\r\n').replace('\r\n','\r\n\r\n');
assert.deepEqual(split(mixed,true).parts, paragraphs);
assert.deepEqual(split('A\u2028B\u2029\n\u00a0\nC\rD',true).parts,['A','B','C','D']);
assert.deepEqual(split('   ',true).parts,[]);
for(const text of [paragraphs.join(' '), paragraphs.join(' ').replaceAll('.','')]){
  assert.equal(text.split(/\s+/).length,2000);
  const {parts,hasLong}=split(text,true);
  assert.ok(hasLong && parts.length>1);
  assert.equal(parts.join(' '),text);
  assert.deepEqual(split(text,false).parts,[text]);
  console.log('2000 words, no breaks:',parts.length,'sections');
}
