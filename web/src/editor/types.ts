import type { AssetInfo } from "./document";

export type EditorAsset = AssetInfo & {
  width: number | null;
  height: number | null;
  content_url: string;
  thumbnail_url: string | null;
  status: string;
};
