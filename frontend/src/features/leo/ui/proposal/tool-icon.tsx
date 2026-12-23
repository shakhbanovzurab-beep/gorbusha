import { FileText, Globe, ListTodo, Mail, MessageSquare } from "lucide-react";

import { LeoOrb } from "@/components/brand/leo-orb";

/** Значок по семейству инструмента (`mail.send` → письмо); незнакомое семейство — кольцо Leo. */
export function ToolIcon({ tool }: { tool: string }) {
  const family = tool.slice(0, tool.indexOf(".") + 1);
  if (family === "mail.") return <Mail className="size-4" />;
  if (family === "notes.") return <FileText className="size-4" />;
  if (family === "slack.") return <MessageSquare className="size-4" />;
  if (family === "tasks.") return <ListTodo className="size-4" />;
  if (family === "web.") return <Globe className="size-4" />;
  return <LeoOrb className="size-5" />;
}
