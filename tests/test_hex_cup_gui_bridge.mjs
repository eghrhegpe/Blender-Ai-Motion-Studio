import test from 'node:test';
import assert from 'node:assert/strict';
import {verifyHexCupGuiStep9,isTrustedHexCupGuiStep9} from '../scripts/hex_cup_gui_bridge.mjs';

test('scoped hex-cup GUI bridge cannot be activated by serialized or absent evidence',()=>{
 assert.equal(verifyHexCupGuiStep9(),null);
 assert.equal(verifyHexCupGuiStep9({compiledContext:{stepIndex:9,operation:'E',level:'equivalent-derived'},receiptBytes:Buffer.from('{"result":"pass"}')}),null);
 assert.equal(isTrustedHexCupGuiStep9({level:'gui-replayed',actualInput:true,sourceStep:9},{stepIndex:9,operation:'E'}),false);
});
