import test from 'node:test';
import assert from 'node:assert/strict';
import {verifyArachneUiRecording,isTrustedGuiVerification} from '../scripts/arachne_gui_evidence.mjs';
import {hudTrust} from '../scripts/arachne_hud.mjs';
test('no absent, fake, serialized or native-source recording can raise GUI trust',()=>{
 assert.equal(verifyArachneUiRecording(),null);
 const claimed={kind:'gui-replayed',software:'Arachne',actualInput:true,checked:true,keys:['G','Y','0.005','Enter']};
 const context={software:'Arachne',case:'ui-flow-object-translation-y',step:1};
 assert.equal(isTrustedGuiVerification(claimed,context),false);
 assert.equal(hudTrust({trustedVerification:claimed,verificationContext:context}).level,'unknown');
 assert.equal(hudTrust({nativeSource:true,trustedVerification:claimed,verificationContext:context}).level,'procedural');
});
