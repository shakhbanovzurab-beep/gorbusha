import {
  Archive,
  Bookmark,
  Briefcase,
  Flag,
  Folder,
  Heart,
  type LucideIcon,
  Package,
  Receipt,
  Star,
  Tag,
  Truck,
  Users,
} from "lucide-react";

import type { FolderIcon } from "../../domain/types";

/** Иконки, из которых человек выбирает вид своей папки; порядок — порядок в списке. */
export const FOLDER_ICONS: Record<FolderIcon, LucideIcon> = {
  folder: Folder,
  briefcase: Briefcase,
  star: Star,
  heart: Heart,
  flag: Flag,
  bookmark: Bookmark,
  receipt: Receipt,
  truck: Truck,
  package: Package,
  users: Users,
  tag: Tag,
  archive: Archive,
};

export const FOLDER_ICON_KEYS = Object.keys(FOLDER_ICONS) as FolderIcon[];
