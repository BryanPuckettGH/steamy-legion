declare module "*/package.json" {
  export const version: string;
}

declare module "*/changes.json" {
  const list: { version: string; date?: string; changes: string[] }[];
  export default list;
}
