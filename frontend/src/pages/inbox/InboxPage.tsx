import { MessageSquare } from "lucide-react";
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
        <section className="workspace flex items-center justify-center p-8">
          <div className="flex max-w-xs flex-col items-center text-center">
            <span className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--line)] bg-[var(--panel)] text-[var(--muted)]">
              <MessageSquare className="h-5 w-5" />
            </span>
            <p className="text-sm font-medium text-[var(--text)]">Chọn một hội thoại để xem.</p>
            <p className="mt-1 text-xs text-[var(--muted)]">
              Tin nhắn từ Webchat, Messenger và Zalo OA sẽ cập nhật theo thời gian thực.
            </p>
          </div>
        </section>
      )}
    </>
  );
}
