import { ChevronRight, Folder, FolderOpen } from "lucide-react";
import type { CategoryFolder } from "./categoryFolders";

type FolderList = {
  folders: CategoryFolder[];
  open: (key: string) => void;
};

export function FolderNavigation({
  folders,
  selected,
  open,
}: FolderList & { selected: string }) {
  const branch = (nodes: CategoryFolder[]) => (
    <ul
      className={
        nodes[0]?.path.length > 1 && nodes[0].path.length <= 6
          ? "folderBranch"
          : undefined
      }
    >
      {nodes.map((node) => {
        const current = selected === node.key;
        const expanded =
          node.children.length > 0 &&
          (current || selected.startsWith(node.key + " / "));
        const Icon = current || expanded ? FolderOpen : Folder;
        return (
          <li key={node.key}>
            <button
              type="button"
              className={current ? "active" : ""}
              aria-current={current ? "page" : undefined}
              aria-expanded={node.children.length ? expanded : undefined}
              onClick={() => open(node.key)}
            >
              <Icon
                size={17}
                aria-hidden="true"
                style={{ color: node.category?.color }}
              />
              <span>{node.name}</span>
              {!!node.children.length && (
                <ChevronRight
                  className="folderArrow"
                  size={14}
                  aria-hidden="true"
                />
              )}
            </button>
            {expanded && branch(node.children)}
          </li>
        );
      })}
    </ul>
  );
  return (
    <nav className="folderNav" aria-label="Source folders">
      {branch(folders)}
    </nav>
  );
}

export function Subfolders({ folders, open }: FolderList) {
  if (!folders.length) return null;
  return (
    <section className="subfolders" aria-label="Subfolders">
      <h2>Subfolders</h2>
      <div className="folderTiles">
        {folders.map((folder) => (
          <button
            type="button"
            key={folder.key}
            onClick={() => open(folder.key)}
          >
            <Folder
              size={19}
              aria-hidden="true"
              style={{ color: folder.category?.color }}
            />
            <span>{folder.name}</span>
            <ChevronRight size={15} aria-hidden="true" />
          </button>
        ))}
      </div>
    </section>
  );
}
