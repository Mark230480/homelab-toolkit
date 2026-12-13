// EENMALIG: zet het GitHub-token in een HomeyScript-global.
//
// 1. Plak je token hieronder tussen de aanhalingstekens.
// 2. Klik op "Test" / Uitvoeren. Je ziet "Token opgeslagen".
// 3. Zet de regel daarna terug naar '' en sla het script op,
//    of verwijder dit script helemaal. Zo staat het token nergens in tekst.

const TOKEN = '';

if (!TOKEN.startsWith('github_pat_')) throw new Error('Plak eerst een token dat begint met github_pat_');
global.set('GITHUB_TOKEN', TOKEN);
log('Token opgeslagen. Maak TOKEN nu weer leeg en sla op.');
