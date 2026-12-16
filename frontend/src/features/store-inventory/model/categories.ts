import {
  bulkUpdateProductCategory,
  createProductCategory,
  deleteProductCategory,
  listProductCategories,
  renameProductCategory,
} from "../api/products-api";

export interface ProductCategory {
  name: string;
  products: number;
}

export interface CategoryBulkInput {
  markupPercent?: number;
  stock?: number;
  /** Пустая строка возвращает товары в режим «Без категории». */
  category?: string;
}

export async function loadCategories(): Promise<ProductCategory[]> {
  const page = await listProductCategories();
  return page.items;
}

export async function addCategory(name: string): Promise<ProductCategory> {
  return createProductCategory(name.trim());
}

export async function renameCategory(name: string, newName: string): Promise<ProductCategory> {
  return renameProductCategory(name.trim(), newName.trim());
}

export async function deleteCategory(name: string): Promise<void> {
  await deleteProductCategory(name);
}

export async function editCategoryProducts(name: string, edit: CategoryBulkInput): Promise<number> {
  const body: {
    name: string;
    markup_percent?: number;
    stock?: number;
    category?: string;
  } = { name };
  if (edit.markupPercent !== undefined) body.markup_percent = edit.markupPercent;
  if (edit.stock !== undefined) body.stock = edit.stock;
  if (edit.category !== undefined) body.category = edit.category;
  return (await bulkUpdateProductCategory(body)).updated;
}
