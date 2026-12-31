# Void Nepal Pvt. Ltd. and the Codynn frontend (sample)

Sample draft, 30 December 2026. Company details come from public pages. Frontend notes reflect what is known about the Codynn admin panel. Code samples are illustrative, not copied from the repository.

## Company overview

Void Nepal Pvt. Ltd. is a software company in Kathmandu that builds EdTech, fintech and business products. Its tagline is “Where Ideas Fill the Void.”

| Item | Detail |
| --- | --- |
| Office | Dhumbarahi / Pipalbot, Kathmandu |
| Website | [voidnepal.com.np](https://www.voidnepal.com.np/about) |
| Email | info@voidnepal.com.np |
| Phone / WhatsApp | +977 9808349417 |
| Hours | 10 AM to 7 PM |
| Founder and CEO | Bishal Khadka |
| Published figures | 3+ years, 20+ projects, 25+ members |

## Products and services

| Product | Purpose |
| --- | --- |
| Codynn | Coding and learning platform |
| BetterSchool | School management |
| GyannApp | Study platform connecting learners |
| Hirynn | Hiring for institutions |
| Investynn | Investment guidance |
| Trackynn | Income and expense tracking |

Services include web and UI/UX design, web and mobile development, backend and APIs, SEO and digital marketing, DevOps and deployment, and IT consultation.

## Codynn frontend: overview

The Codynn admin panel is a Next.js app that talks to a Node.js/Express backend. It covers areas such as blog management and repository management.

| Concern | Approach |
| --- | --- |
| Framework | Next.js |
| Server data | TanStack Query |
| Tables | TanStack Table through a shared GeneralTable component, with server-side sorting |
| UI | shadcn/ui and Tailwind CSS (standard team stack) |
| Login gating | LoginPopup trigger convention, with a shared React Query cache |
| Deployment | Docker and nginx (standard team stack) |

## Data fetching and server-side sorting

The table keeps the sort state, puts it in the query key and lets the API do the ordering. The endpoint and parameter names below are examples.

```tsx
const [sorting, setSorting] = useState<SortingState>([]);
const sort = sorting[0];

const { data, isLoading } = useQuery({
  queryKey: ['blogs', category, sort?.id, sort?.desc],
  queryFn: () =>
    api.get('/blogs', {
      params: {
        category,
        sortBy: sort?.id,
        order: sort?.desc ? 'desc' : 'asc',
      },
    }),
  placeholderData: keepPreviousData,
});

const table = useReactTable({
  data: data?.data.items ?? [],
  columns,
  state: { sorting },
  onSortingChange: setSorting,
  manualSorting: true,
  getCoreRowModel: getCoreRowModel(),
});
```

## Feature patterns

- **Blog management:** create, read, update and delete, with an update dialog and category filtering.
- **Repository management:** dedicated pages in the admin panel.
- **Shared cache:** components that need the same data use the same query key, so they stay in step.

After an update, invalidate the list so every view refreshes:

```tsx
const queryClient = useQueryClient();

const updateBlog = useMutation({
  mutationFn: (blog: Blog) => api.put(`/blogs/${blog.id}`, blog),
  onSuccess: () => queryClient.invalidateQueries({ queryKey: ['blogs'] }),
});
```

## Codynn Labs sandbox

Labs let learners run their own HTML, CSS and JavaScript. The plan is to run that code on a separate domain, labs.voidnepal.com.np, inside a sandboxed iframe, apart from the main codynn.com session. The same sandbox is meant to serve the compiler and the documentation HTML editor.

## Development conventions

- Reuse existing components such as GeneralTable before adding new abstractions.
- Prefer additive changes that leave working logic untouched.
- Keep server data in TanStack Query rather than copying it into local state.

## To confirm before sharing

- Company registration and PAN details, if this is for official use.
- Folder structure, Next.js version, router type and authentication flow.
