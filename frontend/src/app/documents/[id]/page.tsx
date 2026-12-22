"use client";

import { useParams } from "next/navigation";
import { DocumentDetailView } from "@/components/documents/DocumentDetailView";

export default function DocumentDetailPage() {
  const params = useParams();
  const documentId = params?.id as string | undefined;
  return <DocumentDetailView initialId={documentId} />;
}
