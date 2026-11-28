import type { Readable } from "openapi-typescript-helpers";
import type { paths as ServerPaths } from "./generated";
import type { paths as ContractPaths, components } from "./contract";

type RunPaths = Pick<
  ContractPaths,
  Extract<keyof ContractPaths, `/api/runs${string}`>
>;
// A server path can implement only some of the methods in the contract.
type ImplementedMethods<Path> = {
  [
    Method in keyof Path as Exclude<Path[Method], undefined> extends never
      ? never
      : Method
  ]: Path[Method];
};

export type paths = Omit<ServerPaths, keyof RunPaths> & {
  [Path in keyof RunPaths]: Path extends keyof ServerPaths
    ? ImplementedMethods<ServerPaths[Path]> &
        Omit<RunPaths[Path], keyof ImplementedMethods<ServerPaths[Path]>>
    : RunPaths[Path];
};
export type RunSchemas = Readable<components["schemas"]>;
