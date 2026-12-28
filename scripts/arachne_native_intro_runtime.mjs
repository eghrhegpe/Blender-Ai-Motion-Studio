// Exact runtime tuples for the native intro. A version string, a claimed
// source commit, or a CLI digest on its own is not sufficient.
const published=Object.freeze({
 commit:'9b5084f59ce06e45e129710192a976996c4f2f61',
 cli:'bb0eb8c4604c41898e68c60eead2d24fc43152a7bb79542beb6dcade09c58852',
});
// The official stable Windows release's signed file inventory, pinned by
// release asset SHA-256 056aa104365683c842a7d96d9a0300355ac7edcbb3ee77922c398e1c9ffe0224,
// lists workbench/console/arachne.exe with this exact digest. Registered-scene
// and explicitly verified archive-prefix modes may use it; published
// transaction pins stay intact.
const registeredWindows=Object.freeze({
 commit:published.commit,
 cli:'9005106c7e91d6506f4c9f87a3594907fca5bb7971872ec8ad10e15b60963b4f',
 archive:'a9ff0df6effb02dc69975e332644b166ce869364c379c1bd087f1a75eff395a2',
 manifest:'dec295dd2e670ed8a66b25d4c3c794be03949f6a932b4ab809494a0d75c03106',
});
const archivePrefixes=Object.freeze([
 Object.freeze({
  commit:'fefa56c33d593cef0d112ed7af4baac38e156b97',
  cli:'4efec3282f57abc967b613489c4b1a29265c3161030920e7fa0f262362e71d61',
 }),
 // Official Linux CI artifact 17906432449: embedded Debian SHA verified,
 // build-info is clean 0.4.0, CLI digest measured from extracted executable.
 Object.freeze({
  commit:'33470d940a1320e71ec06b82cf1d9b911e504a4d',
  cli:'12145fec7310932343bb18101501071d2fd2ee3d21b5321cbd77c932eb7b68cf',
 }),
]);
export const publishedIntroCommit=published.commit;
export function introRuntimeAllowed(build,cliSha256,archivePrefix){
 if(build?.version!=='0.4.0'||build.sourceDirty!==false)return false;
 if(typeof cliSha256!=='string'||!/^[0-9a-f]{64}$/.test(cliSha256))return false;
 const pins=archivePrefix===true?archivePrefixes:archivePrefix===false?[published]:[];
 return pins.some(pin=>build.sourceCommit===pin.commit&&cliSha256===pin.cli);
}

export function registeredIntroRuntimeAllowed(build,cliSha256,descriptor,platform){
 if(platform==='win32'){
  return build?.version==='0.4.0'&&build.sourceDirty===false&&
   ['windows-x64','win32-x64'].includes(build.platform)&&build.sourceCommit===registeredWindows.commit&&
   cliSha256===registeredWindows.cli&&descriptor?.platform==='windows-x64'&&
   descriptor.version==='0.4.0'&&descriptor.sourceCommit===build.sourceCommit&&
   descriptor.archiveSha256===registeredWindows.archive&&descriptor.manifestSha256===registeredWindows.manifest;
 }
 return platform==='linux'&&introRuntimeAllowed(build,cliSha256,true);
}

// Both opt-in paths demonstrate real geometry from the same verified official
// runtime. An archive-prefix still needs its separate exact replay, archive
// and source camera proof. Old published transaction mode stays Linux-only.
export function archivePrefixRuntimeAllowed(build,cliSha256,descriptor,platform){
 return registeredIntroRuntimeAllowed(build,cliSha256,descriptor,platform);
}
