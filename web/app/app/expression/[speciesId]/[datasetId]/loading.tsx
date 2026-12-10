// Shown at once on navigation while the dataset page renders on the server.
export default function Loading() {
  return (
    <div role="status" className="text-sm italic text-stone-400">
      Loading dataset…
    </div>
  );
}
