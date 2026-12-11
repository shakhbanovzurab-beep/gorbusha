import { useState } from "react";

import { captchaRequired } from "./turnstile-host";

/** Форма, на которой стоит виджет; те же имена сервер ждёт в ответе Siteverify. */
export type CaptchaAction = "sign_in" | "admin_sign_in";

/**
 * Токен Turnstile формы входа. Токен одноразовый: после каждой попытки, удачной или нет, `renew` ставит новый виджет
 * (новый `round` — новый `key`), и следующая попытка ждёт новый токен. `ready` — можно отправлять форму.
 */
export function useCaptchaToken() {
  const [required] = useState(captchaRequired);
  const [token, setToken] = useState<string | null>(null);
  const [round, setRound] = useState(0);
  const renew = () => {
    setToken(null);
    setRound((current) => current + 1);
  };
  return { required, token, ready: !required || token !== null, round, setToken, renew };
}
