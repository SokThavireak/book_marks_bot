import type { Category, SourceGroup } from "./api";

const separator = " / ";

export type CategoryFolder = {
  key: string;
  path: string[];
  name: string;
  source: SourceGroup;
  category?: Category;
  children: CategoryFolder[];
};

export function categoryPath(name: string) {
  const parts = name.split(separator);
  return parts.every((part) => part.trim()) ? parts : [name];
}

export function folderKey(source: string, path: string[] = []) {
  return `folder:${[source, ...path].join(separator).toLowerCase()}`;
}

export function categoryFolders(
  sources: SourceGroup[],
  categories: Category[],
) {
  const roots: CategoryFolder[] = [];
  const index = new Map<string, CategoryFolder>();
  const byId = new Map(categories.map((category) => [category.id, category]));
  for (const source of sources) {
    const root: CategoryFolder = {
      key: folderKey(source.key),
      path: [source.name],
      name: source.name,
      source,
      children: [],
    };
    roots.push(root);
    index.set(root.key, root);
    for (const id of source.category_ids) {
      const category = byId.get(id);
      if (!category) continue;
      const parts = categoryPath(category.name);
      const path: string[] = [];
      let children = root.children;
      for (const name of parts) {
        path.push(name);
        const key = folderKey(source.key, path);
        let folder = index.get(key);
        if (!folder) {
          folder = {
            key,
            path: [source.name, ...path],
            name,
            source,
            children: [],
          };
          index.set(key, folder);
          children.push(folder);
        }
        if (path.length === parts.length) folder.category = category;
        children = folder.children;
      }
    }
  }
  return { roots, index };
}

export function folderOrder(folders: CategoryFolder[]): CategoryFolder[] {
  return folders.flatMap((folder) => [folder, ...folderOrder(folder.children)]);
}
