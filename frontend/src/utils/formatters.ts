export function formatDate(isoDate: string): string {
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) {
    return isoDate;
  }
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(date);
}

export function formatRelativeLabel(status: string): string {
  switch (status) {
    case 'draft':
      return 'Draft Workspace';
    case 'ready':
      return 'Ready';
    default:
      return status;
  }
}
