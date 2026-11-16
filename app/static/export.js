// Shared helper: turn a fetch() response carrying a file into a browser download.
window.DoogeeExport = {
  async download(responsePromise, fallbackName) {
    const response = await responsePromise;
    if (!response.ok) {
      let message = `HTTP ${response.status}`;
      try {
        message = (await response.json()).error || message;
      } catch {
        /* HTML error page: keep the status text */
      }
      const error = new Error(message);
      error.status = response.status;
      throw error;
    }
    const blob = await response.blob();
    const match = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") || "");
    const link = document.createElement("a");
    const url = URL.createObjectURL(blob);
    link.href = url;
    link.download = match ? match[1] : fallbackName;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};
