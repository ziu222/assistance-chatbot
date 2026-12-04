import type { ChannelProvider } from "../../entities/conversation/channel";
import { ConversationWorkspace } from "../../widgets/conversation-workspace/ConversationWorkspace";
import { ConversationList } from "../../widgets/inbox-layout/ConversationList";

export function InboxPage({
  selectedId,
  onSelect,
  provider,
  onProviderChange,
  canManage = false,
}: {
  selectedId: string | null;
  onSelect: (id: string) => void;
  provider: ChannelProvider | null;
  onProviderChange: (provider: ChannelProvider | null) => void;
  canManage?: boolean;
}) {
  return (
    <>
      <aside className="sidebar">
        <ConversationList
          selectedId={selectedId}
          onSelect={onSelect}
          provider={provider}
          onProviderChange={onProviderChange}
        />
      </aside>
      {selectedId ? (
        <ConversationWorkspace
          key={selectedId}
          conversationId={selectedId}
          canManage={canManage}
          onSelectConversation={onSelect}
        />
      ) : (
        <section className="workspace">
          <p className="state">Chọn một hội thoại để xem.</p>
        </section>
      )}
    </>
  );
}
