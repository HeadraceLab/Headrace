"""The Xcode 16 project file of test A-7, cut from insidegui/WWDC 6726675 (WWDC.xcodeproj/project.pbxproj),
moved here unchanged from tests/test_swift_xcode.py (treatment T3 of design G-tests: a Python string, never a
.pbxproj fixture file the scan would read)."""
WWDC = """// !$*UTF8*$!
{
	archiveVersion = 1;
	classes = {
	};
	objectVersion = 74;
	objects = {

/* Begin PBXBuildFile section */
		916228EE2E561B5700232DE6 /* ConcurrencyExtras in Frameworks */ = {isa = PBXBuildFile; productRef = 916228ED2E561B5700232DE6 /* ConcurrencyExtras */; };
		DDF7219D1ECA12780054C503 /* PlayerUI.framework in Frameworks */ = {isa = PBXBuildFile; fileRef = DDF721961ECA12780054C503 /* PlayerUI.framework */; };
/* End PBXBuildFile section */

/* Begin PBXFileReference section */
		DD36A4AC1E478C6A00B2EA88 /* WWDC.app */ = {isa = PBXFileReference; explicitFileType = wrapper.application; includeInIndex = 0; path = WWDC.app; sourceTree = BUILT_PRODUCTS_DIR; };
		DDF721961ECA12780054C503 /* PlayerUI.framework */ = {isa = PBXFileReference; explicitFileType = wrapper.framework; includeInIndex = 0; path = PlayerUI.framework; sourceTree = BUILT_PRODUCTS_DIR; };
/* End PBXFileReference section */

/* Begin PBXFileSystemSynchronizedBuildFileExceptionSet section */
		91F376652E6F6763009468EC /* PBXFileSystemSynchronizedBuildFileExceptionSet */ = {
			isa = PBXFileSystemSynchronizedBuildFileExceptionSet;
			membershipExceptions = (
				Arguments.swift,
				DTFolderMonitor.m,
				"NSImage+Thumbnail.swift",
			);
			target = DD36A4AB1E478C6900B2EA88 /* WWDC */;
		};
		91F3768D2E6F6809009468EC /* PBXFileSystemSynchronizedBuildFileExceptionSet */ = {
			isa = PBXFileSystemSynchronizedBuildFileExceptionSet;
			membershipExceptions = (
				/Localized/Main.storyboard,
				/Localized/Strings.swift,
				Assets.xcassets,
			);
			target = DD36A4AB1E478C6900B2EA88 /* WWDC */;
		};
		91F376E82E6F68AE009468EC /* PBXFileSystemSynchronizedBuildFileExceptionSet */ = {
			isa = PBXFileSystemSynchronizedBuildFileExceptionSet;
			membershipExceptions = (
				.swiftlint.yml,
				Info.plist,
			);
			publicHeaders = (
				PlayerUI.h,
			);
			target = DDF721951ECA12780054C503 /* PlayerUI */;
		};
		91F3770E2E6F68C9009468EC /* PBXFileSystemSynchronizedBuildFileExceptionSet */ = {
			isa = PBXFileSystemSynchronizedBuildFileExceptionSet;
			membershipExceptions = (
				Source/main.swift,
			);
			target = DDC677F11EDA76A100A4E19C /* TranscriptIndexingService */;
		};
/* End PBXFileSystemSynchronizedBuildFileExceptionSet section */

/* Begin PBXFileSystemSynchronizedRootGroup section */
		91F376642E6F6758009468EC /* Helpers */ = {isa = PBXFileSystemSynchronizedRootGroup; exceptions = (91F376652E6F6763009468EC /* PBXFileSystemSynchronizedBuildFileExceptionSet */, ); explicitFileTypes = {}; explicitFolders = (); path = Helpers; sourceTree = "<group>"; };
		91F376792E6F6776009468EC /* MediaDownload */ = {isa = PBXFileSystemSynchronizedRootGroup; explicitFileTypes = {}; explicitFolders = (); path = MediaDownload; sourceTree = "<group>"; };
		91F3768C2E6F67FE009468EC /* Resources */ = {isa = PBXFileSystemSynchronizedRootGroup; exceptions = (91F3768D2E6F6809009468EC /* PBXFileSystemSynchronizedBuildFileExceptionSet */, ); explicitFileTypes = {}; explicitFolders = (); path = Resources; sourceTree = "<group>"; };
		91F376C12E6F68AE009468EC /* PlayerUI */ = {isa = PBXFileSystemSynchronizedRootGroup; exceptions = (91F376E82E6F68AE009468EC /* PBXFileSystemSynchronizedBuildFileExceptionSet */, ); explicitFileTypes = {}; explicitFolders = (); path = PlayerUI; sourceTree = "<group>"; };
		91F3770C2E6F68C9009468EC /* TranscriptIndexingService */ = {isa = PBXFileSystemSynchronizedRootGroup; exceptions = (91F3770E2E6F68C9009468EC /* PBXFileSystemSynchronizedBuildFileExceptionSet */, ); explicitFileTypes = {}; explicitFolders = (); path = TranscriptIndexingService; sourceTree = "<group>"; };
/* End PBXFileSystemSynchronizedRootGroup section */

/* Begin PBXGroup section */
		DD36A4A31E478C6900B2EA88 = {
			isa = PBXGroup;
			children = (
				91F377902E6F6BC9009468EC /* .swiftlint.yml */,
				DD36A4AE1E478C6A00B2EA88 /* WWDC */,
				91F376C12E6F68AE009468EC /* PlayerUI */,
				91F3770C2E6F68C9009468EC /* TranscriptIndexingService */,
				DD36A4AD1E478C6A00B2EA88 /* Products */,
			);
			sourceTree = "<group>";
			wrapsLines = 0;
		};
		DD36A4AD1E478C6A00B2EA88 /* Products */ = {
			isa = PBXGroup;
			children = (
				DD36A4AC1E478C6A00B2EA88 /* WWDC.app */,
				DDF721961ECA12780054C503 /* PlayerUI.framework */,
			);
			name = Products;
			sourceTree = "<group>";
		};
		DD36A4AE1E478C6A00B2EA88 /* WWDC */ = {
			isa = PBXGroup;
			children = (
				91F376642E6F6758009468EC /* Helpers */,
				91F3768C2E6F67FE009468EC /* Resources */,
				91F376792E6F6776009468EC /* MediaDownload */,
			);
			path = WWDC;
			sourceTree = "<group>";
		};
/* End PBXGroup section */

/* Begin PBXNativeTarget section */
		DD36A4AB1E478C6900B2EA88 /* WWDC */ = {
			isa = PBXNativeTarget;
			buildConfigurationList = DD36A4BB1E478C6A00B2EA88 /* Build configuration list for PBXNativeTarget "WWDC" */;
			buildPhases = (
				DD36A4A81E478C6900B2EA88 /* Sources */,
			);
			buildRules = (
			);
			dependencies = (
				DDF7219C1ECA12780054C503 /* PBXTargetDependency */,
			);
			fileSystemSynchronizedGroups = (
				91F376792E6F6776009468EC /* MediaDownload */,
			);
			name = WWDC;
			packageProductDependencies = (
				916228ED2E561B5700232DE6 /* ConcurrencyExtras */,
			);
			productName = WWDC;
			productReference = DD36A4AC1E478C6A00B2EA88 /* WWDC.app */;
			productType = "com.apple.product-type.application";
		};
		DDC677F11EDA76A100A4E19C /* TranscriptIndexingService */ = {
			isa = PBXNativeTarget;
			buildPhases = (
			);
			name = TranscriptIndexingService;
			productType = "com.apple.product-type.xpc-service";
		};
		DDF721951ECA12780054C503 /* PlayerUI */ = {
			isa = PBXNativeTarget;
			buildPhases = (
			);
			fileSystemSynchronizedGroups = (
				91F376C12E6F68AE009468EC /* PlayerUI */,
			);
			name = PlayerUI;
			productType = "com.apple.product-type.framework";
		};
/* End PBXNativeTarget section */

/* Begin PBXProject section */
		DD36A4A41E478C6900B2EA88 /* Project object */ = {
			isa = PBXProject;
			attributes = {
				BuildIndependentTargetsInParallel = YES;
				TargetAttributes = {
					DD36A4AB1E478C6900B2EA88 = {
						CreatedOnToolsVersion = 8.2.1;
						SystemCapabilities = {
							com.apple.iCloud = {
								enabled = 1;
							};
						};
					};
				};
			};
			buildConfigurationList = DD36A4A71E478C6900B2EA88 /* Build configuration list for PBXProject "WWDC" */;
			mainGroup = DD36A4A31E478C6900B2EA88;
			projectDirPath = "";
			projectRoot = "";
			targets = (
				DD36A4AB1E478C6900B2EA88 /* WWDC */,
				DDF721951ECA12780054C503 /* PlayerUI */,
				DDC677F11EDA76A100A4E19C /* TranscriptIndexingService */,
			);
		};
/* End PBXProject section */

/* Begin PBXSourcesBuildPhase section */
		DD36A4A81E478C6900B2EA88 /* Sources */ = {
			isa = PBXSourcesBuildPhase;
			buildActionMask = 2147483647;
			files = (
			);
			runOnlyForDeploymentPostprocessing = 0;
		};
/* End PBXSourcesBuildPhase section */

/* Begin PBXTargetDependency section */
		DDF7219C1ECA12780054C503 /* PBXTargetDependency */ = {
			isa = PBXTargetDependency;
			target = DDF721951ECA12780054C503 /* PlayerUI */;
			targetProxy = DDF7219B1ECA12780054C503 /* PBXContainerItemProxy */;
		};
/* End PBXTargetDependency section */

/* Begin XCBuildConfiguration section */
		DD36A4BC1E478C6A00B2EA88 /* Debug */ = {
			isa = XCBuildConfiguration;
			buildSettings = {
				LD_RUNPATH_SEARCH_PATHS = (
					"$(inherited)",
					"@executable_path/../Frameworks",
				);
				PRODUCT_BUNDLE_IDENTIFIER = io.wwdc.app;
				PRODUCT_NAME = "$(TARGET_NAME)";
			};
			name = Debug;
		};
/* End XCBuildConfiguration section */

/* Begin XCConfigurationList section */
		DD36A4BB1E478C6A00B2EA88 /* Build configuration list for PBXNativeTarget "WWDC" */ = {
			isa = XCConfigurationList;
			buildConfigurations = (
				DD36A4BC1E478C6A00B2EA88 /* Debug */,
			);
			defaultConfigurationIsVisible = 0;
			defaultConfigurationName = Release;
		};
/* End XCConfigurationList section */
	};
	rootObject = DD36A4A41E478C6900B2EA88 /* Project object */;
}
"""
