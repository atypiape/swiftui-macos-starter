#if DEBUG
import SwiftUI

extension AppLanguage {
    var galleryTitle: String { galleryLabel("UI Gallery", "界面示例") }

    func galleryLabel(_ english: String, _ simplifiedChinese: String) -> String {
        locale.language.languageCode?.identifier == "zh" ? simplifiedChinese : english
    }
}

enum GalleryPage: String, CaseIterable, Identifiable {
    case forms, controls, states, dialogs, collections
    var id: Self { self }

    var icon: String {
        switch self {
        case .forms: "rectangle.and.pencil.and.ellipsis"
        case .controls: "switch.2"
        case .states: "circle.lefthalf.filled"
        case .dialogs: "rectangle.on.rectangle"
        case .collections: "list.bullet.rectangle"
        }
    }

    func title(chinese: Bool) -> String {
        switch self {
        case .forms: chinese ? "表单" : "Forms"
        case .controls: chinese ? "控件" : "Controls"
        case .states: chinese ? "状态" : "States"
        case .dialogs: chinese ? "对话框" : "Dialogs"
        case .collections: chinese ? "集合" : "Collections"
        }
    }
}

struct GalleryView: View {
    let withSidebar: Bool
    @Environment(\.locale) private var locale
    @State private var page: GalleryPage?
    @State private var name = ""
    @State private var notes = ""
    @State private var enabled = true
    @State private var style = 0
    @State private var quantity = 2
    @State private var level = 0.6
    @State private var demoState = DemoState.empty
    @State private var alert = false
    @State private var sheet = false
    @State private var confirmation = false
    @State private var selection: Set<String> = []

    init(withSidebar: Bool, initialPage: GalleryPage) {
        self.withSidebar = withSidebar
        _page = State(initialValue: initialPage)
    }

    var body: some View {
        Group {
            if withSidebar {
                NavigationSplitView {
                    List(GalleryPage.allCases, selection: $page) { item in
                        Label(item.title(chinese: chinese), systemImage: item.icon)
                            .tag(item)
                    }
                    .navigationSplitViewColumnWidth(min: 165, ideal: 185)
                } detail: {
                    detail
                }
            } else {
                VStack(spacing: 0) {
                    Picker(copy("Examples", "示例"), selection: $page) {
                        ForEach(GalleryPage.allCases) { item in
                            Text(item.title(chinese: chinese)).tag(Optional(item))
                        }
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                    .padding([.top, .horizontal])
                    detail
                }
            }
        }
        .frame(minWidth: withSidebar ? 570 : 460, minHeight: 410)
        .toolbar {
            Menu {
                Button(copy("Reset Fields", "重置字段"), action: reset)
                Button(copy("Show Controls", "查看控件")) { page = .controls }
            } label: {
                Label(copy("Examples", "示例"), systemImage: "ellipsis.circle")
            }
        }
    }

    private var chinese: Bool { locale.language.languageCode?.identifier == "zh" }
    private func copy(_ english: String, _ simplifiedChinese: String) -> String {
        chinese ? simplifiedChinese : english
    }

    @ViewBuilder
    private var detail: some View {
        switch page ?? .forms {
        case .forms: forms
        case .controls: controls
        case .states: states
        case .dialogs: dialogs
        case .collections: collections
        }
    }

    private var forms: some View {
        Form {
            Section(copy("Horizontal form", "水平表单")) {
                TextField(copy("Name", "名称"), text: $name, prompt: Text(copy("Untitled", "未命名")))
                Toggle(copy("Enabled", "已启用"), isOn: $enabled)
                Picker(copy("Style", "样式"), selection: $style) {
                    Text(copy("Standard", "标准")).tag(0)
                    Text(copy("Compact", "紧凑")).tag(1)
                }
            }

            Section(copy("Vertical form", "垂直表单")) {
                VStack(alignment: .leading, spacing: 6) {
                    Text(copy("Notes", "备注"))
                    TextField(copy("Notes", "备注"), text: $notes, axis: .vertical)
                        .labelsHidden()
                        .lineLimit(3...5)
                }
                Button(copy("Reset Fields", "重置字段"), action: reset)
            }
        }
        .formStyle(.grouped)
    }

    private var controls: some View {
        Form {
            Section(copy("Selection", "选择")) {
                Toggle(copy("Show details", "显示详情"), isOn: $enabled)
                Picker(copy("Layout", "布局"), selection: $style) {
                    Text(copy("Standard", "标准")).tag(0)
                    Text(copy("Compact", "紧凑")).tag(1)
                }
                .pickerStyle(.segmented)
            }

            Section(copy("Values", "数值")) {
                Stepper(value: $quantity, in: 1...5) {
                    LabeledContent(copy("Quantity", "数量"), value: String(quantity))
                }
                Slider(value: $level) { Text(copy("Progress", "进度")) }
                ProgressView(value: level)
            }

            Section(copy("Actions", "操作")) {
                HStack {
                    Button(copy("Apply", "应用")) { page = .states; demoState = .success }
                        .buttonStyle(.borderedProminent)
                    Button(copy("Reset", "重置"), action: reset)
                }
            }
        }
        .formStyle(.grouped)
    }

    private var states: some View {
        VStack(spacing: 10) {
            Picker(copy("State", "状态"), selection: $demoState) {
                Text(copy("Empty", "空状态")).tag(DemoState.empty)
                Text(copy("Loading", "加载中")).tag(DemoState.loading)
                Text(copy("Success", "成功")).tag(DemoState.success)
                Text(copy("Error", "错误")).tag(DemoState.error)
            }
            .pickerStyle(.segmented)
            .padding([.horizontal, .top])
            Group {
                switch demoState {
                case .empty:
                    ContentUnavailableView(copy("No items", "暂无项目"), systemImage: "tray")
                case .loading:
                    ProgressView(copy("Loading…", "正在加载…"))
                case .success:
                    ContentUnavailableView(copy("Changes saved", "更改已保存"), systemImage: "checkmark.circle")
                case .error:
                    ContentUnavailableView {
                        Label(copy("Could not load", "加载失败"), systemImage: "exclamationmark.triangle")
                    } actions: {
                        Button(copy("Try Again", "重试")) { demoState = .success }
                    }
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    private var dialogs: some View {
        Form {
            Section(copy("Presentation", "弹出方式")) {
                Button(copy("Show Alert", "显示提醒")) { alert = true }
                Button(copy("Show Sheet", "显示表单页")) { sheet = true }
                Button(copy("Show Confirmation", "显示确认对话框")) { confirmation = true }
            }
        }
        .formStyle(.grouped)
        .alert(copy("Changes saved", "更改已保存"), isPresented: $alert) {
            Button(copy("OK", "好"), role: .cancel) {}
        }
        .sheet(isPresented: $sheet) {
            VStack(spacing: 16) {
                Text(copy("Example sheet", "表单页示例")).font(.headline)
                Button(copy("Done", "完成")) { sheet = false }
                    .keyboardShortcut(.defaultAction)
            }
            .padding(32)
            .frame(minWidth: 300)
        }
        .confirmationDialog(copy("Reset fields?", "重置字段？"), isPresented: $confirmation,
                            titleVisibility: .visible) {
            Button(copy("Reset", "重置"), role: .destructive, action: reset)
            Button(copy("Cancel", "取消"), role: .cancel) {}
        }
    }

    private var collections: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(copy("List", "列表")).font(.headline)
            List {
                Label(copy("Documents", "文稿"), systemImage: "doc")
                Label(copy("Downloads", "下载"), systemImage: "arrow.down.circle")
            }
            .listStyle(.bordered)
            .frame(height: 88)

            Text(copy("Table", "表格")).font(.headline)
            Table([
                Example(id: "a", name: copy("Design", "设计"), status: copy("Ready", "已就绪")),
                Example(id: "b", name: copy("Review", "审查"), status: copy("Pending", "待处理")),
                Example(id: "c", name: copy("Archive", "归档"), status: copy("Complete", "已完成")),
            ], selection: $selection) {
                TableColumn(copy("Name", "名称"), value: \.name)
                TableColumn(copy("Status", "状态"), value: \.status)
            }
        }
        .padding()
    }

    private enum DemoState { case empty, loading, success, error }

    private struct Example: Identifiable {
        let id: String
        let name: String
        let status: String
    }

    private func reset() {
        name = ""
        notes = ""
        enabled = true
        style = 0
        quantity = 2
        level = 0.6
        demoState = .empty
        selection = []
    }
}
#endif
