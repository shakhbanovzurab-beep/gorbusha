/** Opens a freshly requested PDF in a new browser tab instead of downloading it. */
export async function openPdfInNewTab(load: () => Promise<Blob>): Promise<void> {
  const tab = window.open("", "_blank");
  if (!tab) throw new Error("popup_blocked");
  tab.opener = null;
  try {
    const blob = await load();
    const file = blob.type === "application/pdf" ? blob : new Blob([blob], { type: "application/pdf" });
    const url = URL.createObjectURL(file);
    tab.location.replace(url);
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (error) {
    tab.close();
    throw error;
  }
}
