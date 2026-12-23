import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../lib/api";

export function useDocuments() {
  return useQuery({ queryKey: ["documents"], queryFn: api.listDocuments });
}

export function useDocument(id) {
  return useQuery({
    queryKey: ["documents", id],
    queryFn: () => api.getDocument(id),
    enabled: id != null,
  });
}

function useInvalidate() {
  const queryClient = useQueryClient();
  return () => {
    queryClient.invalidateQueries({ queryKey: ["documents"] });
    queryClient.invalidateQueries({ queryKey: ["summary"] });
  };
}

export function useUploadDocument() {
  const invalidate = useInvalidate();
  return useMutation({ mutationFn: api.uploadDocument, onSettled: invalidate });
}

export function useDeleteDocument() {
  const invalidate = useInvalidate();
  return useMutation({ mutationFn: api.deleteDocument, onSuccess: invalidate });
}
