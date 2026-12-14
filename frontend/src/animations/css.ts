export function addFlag(setter: (f: (s:any)=>any) => void, key: keyof any) {
  setter((s:any) => ({ ...s, [key]: true }));
}
export function removeFlag(setter: (f: (s:any)=>any) => void, key: keyof any) {
  setter((s:any) => ({ ...s, [key]: false }));
}
