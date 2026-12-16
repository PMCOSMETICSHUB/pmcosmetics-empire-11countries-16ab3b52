import SwiftUI
import PMBeautyAssistantCatalogContracts

/// Read-only native catalog search surface. The host app supplies its existing
/// authenticated catalog adapter; this view never accesses credentials or writes data.
@available(iOS 26.0, macOS 26.0, *)
public struct CatalogSearchView: View {
    private let catalog: any ProductCatalogSearching

    @State private var query = ""
    @State private var products: [CatalogProductRecord] = []
    @State private var isSearching = false
    @State private var hasSearched = false
    @State private var showingError = false

    public init(catalog: any ProductCatalogSearching) {
        self.catalog = catalog
    }

    public var body: some View {
        NavigationStack {
            VStack(spacing: 16) {
                HStack(spacing: 12) {
                    Image(systemName: "magnifyingglass")
                        .foregroundStyle(.secondary)
                    TextField("Search products, brands, or categories", text: $query)
                        .catalogSearchInputBehavior()
                        .onSubmit { Task { await search() } }
                        .accessibilityLabel("Search published products")
                    if !query.isEmpty {
                        Button {
                            query = ""
                            products = []
                            hasSearched = false
                        } label: {
                            Image(systemName: "xmark.circle.fill")
                                .foregroundStyle(.secondary)
                        }
                        .accessibilityLabel("Clear search")
                    }
                }
                .padding(12)
                .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 14))

                Button {
                    Task { await search() }
                } label: {
                    HStack {
                        if isSearching { ProgressView().tint(.white) }
                        Text(isSearching ? "Searching…" : "Search")
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 12)
                }
                .buttonStyle(.borderedProminent)
                .disabled(isSearching || query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)

                if products.isEmpty && hasSearched && !isSearching {
                    ContentUnavailableView.search(text: query)
                } else {
                    List(products, id: \.productID) { product in
                        VStack(alignment: .leading, spacing: 5) {
                            Text(product.name)
                                .font(.headline)
                            if let brand = product.brand, !brand.isEmpty {
                                Text(brand).font(.subheadline).foregroundStyle(.secondary)
                            }
                            HStack {
                                if let category = product.category, !category.isEmpty {
                                    Text(category)
                                }
                                Spacer()
                                if let price = product.publicPrice {
                                    Text(price, format: .currency(code: product.currency ?? "EGP"))
                                        .fontWeight(.semibold)
                                }
                            }
                            .font(.caption)
                            .foregroundStyle(.secondary)
                        }
                        .padding(.vertical, 4)
                        .accessibilityElement(children: .combine)
                    }
                    .listStyle(.plain)
                }
                Spacer(minLength: 0)
            }
            .padding()
            .navigationTitle("PM Cosmetics Hub")
            .alert("Search unavailable", isPresented: $showingError) {
                Button("OK", role: .cancel) { }
            } message: {
                Text("Please try again. No catalog data was changed.")
            }
        }
    }

    @MainActor
    private func search() async {
        let normalizedQuery = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !normalizedQuery.isEmpty, normalizedQuery.count <= 120 else {
            products = []
            hasSearched = false
            return
        }

        isSearching = true
        hasSearched = false
        defer { isSearching = false }

        do {
            let records = try await catalog.searchPublishedProducts(
                matching: normalizedQuery,
                limit: 10
            )
            products = CatalogProductEligibility.filter(records, limit: 10)
            hasSearched = true
        } catch {
            products = []
            showingError = true
        }
    }
}

private extension View {
    @ViewBuilder
    func catalogSearchInputBehavior() -> some View {
#if os(iOS)
        self
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            .submitLabel(.search)
#else
        self
#endif
    }
}
