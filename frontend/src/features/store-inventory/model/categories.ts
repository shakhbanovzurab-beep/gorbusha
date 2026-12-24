import type { StoreProductCategoryOut } from "../api/products-api";
import {
  bulkUpdateProductCategory,
  createProductCategory,
  deleteProductCategory,
  listProductCategories,
  moveProductCategory,
  renameProductCategory,
} from "../api/products-api";

export interface ProductCategory {
  id: string;
  name: string;
  parentId: string | null;
  products: number;
  totalProducts: number;
}

export interface CategoryBulkInput {
  markupPercent?: number;
  stock?: number;
  /** Пустая строка возвращает товары в режим «Без категории». */
  category?: string;
}

function categoryOf(row: StoreProductCategoryOut): ProductCategory {
  return {
    id: row.id,
    name: row.name,
    parentId: row.parent_id,
    products: row.products,
    totalProducts: row.total_products,
  };
}

export async function loadCategories(): Promise<ProductCategory[]> {
  const page = await listProductCategories();
  return page.items.map(categoryOf);
}

/** Дерево категорий магазина: один запрос на экран товаров и на настройку трансляции. */
export const categoriesQuery = { queryKey: ["store-categories"], queryFn: loadCategories };

export async function addCategory(name: string, parentId: string | null = null): Promise<ProductCategory> {
  return categoryOf(await createProductCategory(name.trim(), parentId));
}

export async function renameCategory(name: string, newName: string): Promise<ProductCategory> {
  return categoryOf(await renameProductCategory(name.trim(), newName.trim()));
}

export async function moveCategory(name: string, parentId: string | null): Promise<ProductCategory> {
  return categoryOf(await moveProductCategory(name.trim(), parentId));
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
