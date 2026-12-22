import { MessagingSocket } from "./socket";

type Frame = Record<string, unknown>;

/** Кто слушает сокет аккаунта: звонки — на каждой странице, переписка — пока открыт мессенджер. */
export interface SocketListener {
  frame: (frame: Frame) => void;
  status?: (open: boolean) => void;
  /** Сокет готов: в первый раз и после каждого обрыва; пропущенное читается с сервера. */
  ready?: (resumed: boolean) => void;
}

export interface SocketSeat {
  send: (frame: Frame) => boolean;
  leave: () => void;
}

interface Shared {
  accountId: string;
  socket: MessagingSocket;
  listeners: Set<SocketListener>;
  /** Приветствие сервера, пока сокет открыт: его получает и тот, кто сел позже. */
  hello: Frame | null;
  /** Кадры вызовов, которые звонят сейчас: модуль звонков мог сесть к сокету позже переписки. */
  ringing: Map<string, Frame[]>;
}

const RINGING = new Set(["call.invite", "call.ice"]);

function rememberRinging(ringing: Shared["ringing"], frame: Frame): void {
  const callId = String(frame.call_id ?? "");
  if (callId === "") return;
  if (!RINGING.has(String(frame.type))) ringing.delete(callId);
  else if (frame.type === "call.invite") ringing.set(callId, [frame]);
  else ringing.get(callId)?.push(frame);
}

// Один сокет на вкладку: переписка и звонки идут по нему вместе, сервер не держит второй.
let shared: Shared | null = null;

function connect(accountId: string): Shared {
  const listeners = new Set<SocketListener>();
  const each = (tell: (listener: SocketListener) => void) => {
    for (const listener of [...listeners]) tell(listener);
  };
  const next: Shared = {
    accountId,
    listeners,
    hello: null,
    ringing: new Map(),
    socket: new MessagingSocket({
      frame: (frame) => {
        if (frame.type === "hello") next.hello = frame;
        rememberRinging(next.ringing, frame);
        each((listener) => listener.frame(frame));
      },
      status: (open) => {
        if (!open) {
          next.hello = null;
          next.ringing.clear();
        }
        each((listener) => listener.status?.(open));
      },
      ready: (resumed) => each((listener) => listener.ready?.(resumed)),
    }),
  };
  void next.socket.open(accountId);
  return next;
}

/** Занять место у сокета аккаунта; сокет закрывается, когда ушёл последний. */
export function joinSocket(accountId: string, listener: SocketListener): SocketSeat {
  if (shared?.accountId !== accountId) {
    // Человек перешёл в другой свой портал: слушатели прежнего аккаунта уйдут сами.
    shared?.socket.close();
    shared = connect(accountId);
  }
  const mine = shared;
  mine.listeners.add(listener);
  if (mine.hello) {
    listener.frame(mine.hello);
    listener.status?.(true);
    listener.ready?.(false);
    for (const frame of [...mine.ringing.values()].flat()) listener.frame(frame);
  }
  return {
    send: (frame) => mine.socket.send(frame),
    leave: () => {
      mine.listeners.delete(listener);
      if (mine.listeners.size > 0) return;
      mine.socket.close();
      if (shared === mine) shared = null;
    },
  };
}
