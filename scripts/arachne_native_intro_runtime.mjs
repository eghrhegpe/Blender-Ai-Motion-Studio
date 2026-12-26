// Exact runtime tuples for the native intro. A version string, a claimed
// source commit, or a CLI digest on its own is not sufficient.
const published=Object.freeze({
 commit:'9b5084f59ce06e45e129710192a976996c4f2f61',
 cli:'bb0eb8c4604c41898e68c60eead2d24fc43152a7bb79542beb6dcade09c58852',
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
