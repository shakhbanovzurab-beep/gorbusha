/**
 * Отправка части файла в бакет по подписанной ссылке: с таймаутом по размеру и повторами.
 * Подключения к хранилищу Timeweb время от времени обрываются (до трети попыток висят без ответа),
 * а у браузера нет короткого таймаута: без повторов загрузка «зависала» на минуты.
 */

const ATTEMPTS = 6;
const BASE_TIMEOUT_MS = 15_000;
const BYTES_PER_SECOND = 200 * 1024;
// Эти заголовки браузер ставит сам и не даёт задать: подпись совпадает и без них.
const FORBIDDEN = new Set(["content-length", "host"]);

class PartUploadError extends Error {
  constructor(
    message: string,
    readonly retryable: boolean,
  ) {
    super(message);
  }
}

/** Sends one part; `onSent` gets the bytes of this part already sent. Retries a dropped connection. */
export async function putPart(
  url: string,
  headers: Record<string, string>,
  body: Blob,
  onSent?: (bytes: number) => void,
): Promise<void> {
  for (let attempt = 1; ; attempt += 1) {
    try {
      await sendOnce(url, headers, body, onSent);
      return;
    } catch (error) {
      const retryable = error instanceof PartUploadError && error.retryable;
      if (!retryable || attempt >= ATTEMPTS) throw error;
      onSent?.(0);
      await new Promise((resolve) => setTimeout(resolve, 500 * attempt));
    }
  }
}

function sendOnce(
  url: string,
  headers: Record<string, string>,
  body: Blob,
  onSent?: (bytes: number) => void,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("PUT", url);
    for (const [name, value] of Object.entries(headers)) {
      if (!FORBIDDEN.has(name.toLowerCase())) request.setRequestHeader(name, value);
    }
    request.timeout = BASE_TIMEOUT_MS + (body.size / BYTES_PER_SECOND) * 1000;
    request.upload.onprogress = (event) => onSent?.(event.loaded);
    request.onload = () => {
      if (request.status >= 200 && request.status < 300) resolve();
      else reject(new PartUploadError(`upload_status_${request.status}`, request.status >= 500));
    };
    request.onerror = () => reject(new PartUploadError("upload_connection_failed", true));
    request.ontimeout = () => reject(new PartUploadError("upload_timeout", true));
    request.send(body);
  });
}
