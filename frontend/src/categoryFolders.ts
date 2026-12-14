import type { Category } from "./api";

const separator = " / ";

export type CategoryFolder = {
  key: string;
  path: string[];
  name: string;
  category?: Category;
  children: CategoryFolder[];
};

export function categoryPath(name: string) {
  const parts = name.split(separator);
  return parts.every((part) => part.trim()) ? parts : [name];
}

export function folderKey(path: string[]) {
  return `folder:${path.join(separator).toLowerCase()}`;
}

export function categoryFolders(categories: Category[]) {
  const roots: CategoryFolder[] = [];
  const index = new Map<string, CategoryFolder>();
  for (const category of categories) {
    if (category.site_key) continue;
    const parts = categoryPath(category.name);
    const path: string[] = [];
    let children = roots;
    for (const name of parts) {
      path.push(name);
      const key = folderKey(path);
      let folder = index.get(key);
      if (!folder) {
        folder = {
          key,
          path: [...path],
          name,
          children: [],
        };
        index.set(key, folder);
        children.push(folder);
      }
      if (path.length === parts.length) folder.category = category;
      children = folder.children;
    }
  }
  return { roots, index };
}
