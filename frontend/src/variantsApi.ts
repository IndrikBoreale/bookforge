import { p, post, request, type Body, type Model, type Project } from './api'

// Plot variants (M31): another turn of the story from a chapter on, as a project of its own.
// Types come from the generated OpenAPI schema (see api.ts).

export type VariantInfo = Model<'VariantInfo'>
export type VariantOverview = Model<'VariantOverview'>
export type VariantComparison = Model<'VariantComparison'>
export type ComparedChapter = Model<'ComparedChapter'>
export type VersionChapter = Model<'VersionChapter'>
export type DiscardedVariant = Model<'DiscardedVariant'>
export type AdoptionPreview = Model<'AdoptionPreview'>
export type AdoptedVariant = Model<'AdoptedVariant'>
export type VariantCreate = Body<'VariantCreate'>

/** Whether a variant shares this chapter with its original and may not change it. */
export const isShared = (project: Project, number: number) => !!project.variant_of && number < (project.branch_from ?? 1)

export const variantsApi = {
  overview: (slug: string) => request<VariantOverview>(`${p(slug)}/variants`),
  /** The variant next to its original; `variant` is the variant's slug. */
  comparison: (variant: string) => request<VariantComparison>(`${p(variant)}/variants/comparison`),
  create: (slug: string, data: VariantCreate) => post<Project>(`${p(slug)}/variants`, data),
  /** Takes the shared chapters the original changed over into the variant. */
  update: (variant: string) => post<VariantOverview>(`${p(variant)}/variants/update`),
  /** Backs the variant up and deletes it. */
  discard: (variant: string) => post<DiscardedVariant>(`${p(variant)}/variants/discard`),
  /** What adopting the variant would replace; changes nothing. */
  adoption: (variant: string) => request<AdoptionPreview>(`${p(variant)}/variants/adoption`),
  /** Backs both versions up, takes the variant's chapters over into the original and deletes the variant. */
  adopt: (variant: string) => post<AdoptedVariant>(`${p(variant)}/variants/adopt`),
}
