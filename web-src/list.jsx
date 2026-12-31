// SPDX-License-Identifier: Apache-2.0
/** Lista rozmów jak inne listy XBPM: kafelki albo tabela, szukanie, litery i strony. */
import { ui, useCurrentUser } from "@xbpm/sdk";
import { AudioLines, Plus, SearchX } from "lucide-react";
import { useState } from "react";
import { HOME, useLoad } from "./common";
import { useTexts } from "./texts";

export function ConversationList() {
  const t = useTexts();
  const { Alert, AlphaBar, EmptyState, FilterBar, LinkButton, Page, Pagination, ProgressIndicator, ShareButton, Tile, TileActions, TileGrid, TileIcon } = ui;
  const { data, error, setError, load } = useLoad("/x/talker/conversations?limit=1000");
  const { can } = useCurrentUser();
  const [query, setQuery] = useState("");
  const [letter, setLetter] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = ui.usePageSize();
  const items = data?.items;
  const needle = query.trim().toLocaleLowerCase("pl");
  const found = (items ?? []).filter((c) => c.name.toLocaleLowerCase("pl").includes(needle));
  const matching = found.filter((c) => ui.matchesLetter(c.name, letter));
  const here = Math.min(page, ui.pageCount(matching.length, size));
  const shown = ui.pageSlice(matching, here, size);

  return (
    <Page
      title="Talker"
      actions={
        can("talker.manage") && (
          <LinkButton to={`${HOME}/new`} variant="primary">
            <Plus size={14} aria-hidden />
            {t("add")}
          </LinkButton>
        )
      }
    >
      {error && <Alert>{error}</Alert>}
      <ProgressIndicator active={!items && !error} />
      {items?.length > 0 && (
        <>
          <FilterBar viewToggle search={query} onSearch={(q) => (setQuery(q), setPage(1))} searchLabel={t("search")} label={t("search")} active={[]} />
          <AlphaBar top letters={ui.letterCounts(found.map((c) => c.name))} value={letter} onChange={(l) => (setLetter(l), setPage(1))} />
        </>
      )}
      {items && !items.length && <EmptyState icon={AudioLines} text={t("empty")} />}
      {items?.length > 0 && !matching.length && <EmptyState icon={SearchX} text={t("none_found")} />}
      {shown.length > 0 && (
        <TileGrid label="Talker">
          {shown.map((c) => (
            <Tile
              key={c.id}
              to={`${HOME}/${c.id}`}
              mark={<TileIcon icon={AudioLines} />}
              title={c.name}
              subtitle={`${t(`language_${c.language}`)} · ${t("fields_count").replace("{count}", c.fields)}`}
              action={
                c.can_edit && can("talker.manage") ? (
                  <TileActions
                    editTo={`${HOME}/${c.id}`}
                    name={c.name}
                    deletePath={`/x/talker/conversations/${c.id}`}
                    deleteTitle={t("delete_title")}
                    deleteMessage={t("delete_text")}
                    onDeleted={load}
                    onError={setError}
                    extra={<ShareButton kind="x.talker.conversation" id={c.id} name={c.name} visibility={c.visibility} onChanged={load} />}
                  />
                ) : undefined
              }
            />
          ))}
        </TileGrid>
      )}
      <Pagination top page={here} size={size} total={matching.length} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
    </Page>
  );
}
