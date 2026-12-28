/**
 * Delivering a generated report to the person who asked for it.
 *
 * A browser is allowed to refuse a programmatic download, and it does so
 * silently: the click lands, no file appears, no error is raised. That is
 * indistinguishable from a broken button unless the page keeps the file and
 * says so. So delivery always returns the object URL, and the caller offers it
 * as a link. The download is the convenience; the link is the guarantee.
 */

export class FileDeliveryError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "FileDeliveryError";
  }
}

export interface DeliveredFile {
  /** The name the file is saved under, and the name the page shows. */
  fileName: string;
  /** Object URL for the delivered bytes. Kept alive so the page can offer it. */
  url: string;
}

/**
 * Hand `blob` to the browser as a download and return the URL it came from.
 *
 * Throws FileDeliveryError, with a sentence a person can act on, when there is
 * nothing to deliver or the browser has no way to hold the bytes.
 */
export async function deliverFile(blob: Blob, fileName: string): Promise<DeliveredFile> {
  if (!blob || !blob.size) {
    throw new FileDeliveryError("The report came back empty, so there is nothing to save.");
  }
  if (typeof document === "undefined") {
    throw new FileDeliveryError("The report can only be saved from the page that generated it.");
  }
  if (typeof URL === "undefined" || typeof URL.createObjectURL !== "function") {
    throw new FileDeliveryError(
      "This browser cannot hold the report as a file. Open the report in a desktop browser to save it.",
    );
  }

  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();

  // Deliberately not revoked: a browser that suppressed the download leaves the
  // person with nothing, and the page points them at this URL instead.
  return { fileName, url };
}
