import { isTooLong } from "@/lib/limits";

/**
 * Says how much to cut when a text is too long, and nothing otherwise. Used instead of the
 * textarea's `maxLength`, which would silently drop the end of a pasted text.
 */
export default function TextLimitNote({ text, limit }: { text: string; limit: number }) {
  if (!isTooLong(text, limit)) return null;
  return (
    <p role="alert" className="mt-2 text-sm text-red-700">
      This text is too long: {text.trim().length.toLocaleString("en-US")} characters. Shorten it to{" "}
      {limit.toLocaleString("en-US")} or fewer.
    </p>
  );
}
