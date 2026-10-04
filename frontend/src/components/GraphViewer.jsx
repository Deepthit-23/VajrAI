// Placeholder for the transaction network graph.
// TODO (Member 2): add a graph endpoint and draw the account's neighbourhood
// here (e.g. with a library like react-force-graph or vis-network).
export default function GraphViewer({ accountId, receiverId }) {
  return (
    <div className="flex h-40 items-center justify-center rounded border border-dashed text-sm text-gray-400">
      Network graph placeholder: {accountId} → {receiverId}
    </div>
  );
}
